"""WP-01 — ActionExecutor-lite (audit-only): guard/risk/audit + redirect chat_service."""
import pytest
from sqlalchemy import select

from app.db.seed import get_default_user
from app.models import (
    AiModel,
    AiProvider,
    Conversation,
    ConversationSetting,
    ToolAudit,
    UsageLog,
)
from app.services import chat_service
from app.services.agent.approval import ApprovalPolicy, Risk
from app.services.agent.executor import ActionExecutor
from app.services.agent.guards import LoopGuard
from app.services.providers import factory
from app.services.providers.base import AIProvider, AIResult
from app.services.tools import ToolExecutor, ToolSpec


def _mk_conv(db):
    user = get_default_user(db)
    model = db.scalar(select(AiModel).join(AiProvider)
                      .where(AiProvider.name == "ollama"))
    conv = Conversation(user_id=user.id)
    db.add(conv)
    db.flush()
    db.add(ConversationSetting(conversation_id=conv.id, model_id=model.id))
    db.commit()
    return user, conv


def _mk_executor(db, handlers=None, specs=None, policy=None, guard=None):
    user, conv = _mk_conv(db)
    handlers = handlers or {}
    specs = specs or [
        ToolSpec(name=name, description="test",
                 parameters={"type": "object", "properties": {}})
        for name in handlers
    ]
    tools = ToolExecutor(specs, handlers)
    return ActionExecutor(
        tools, db, run_id="run-abc", user_id=user.id,
        conversation_id=conv.id, policy=policy, guard=guard,
    ), user, conv


# ---------- audit: mọi lượt gọi tool đều được ghi ----------

@pytest.mark.asyncio
async def test_read_tool_duoc_audit(db):
    async def ok_tool(args):
        return {"ok": True, "n": 7}

    action, user, conv = _mk_executor(
        db, handlers={"demo": ok_tool},
        specs=[ToolSpec(name="demo", description="",
                        parameters={"type": "object",
                                    "properties": {"n": {"type": "integer"}}})],
        policy=ApprovalPolicy(mode="audit"),
    )
    # ép risk=READ cho tool test
    action._policy.classify = lambda name: Risk.READ

    log = await action.run("demo", {"n": 7})
    assert log.ok is True

    row = db.scalar(select(ToolAudit))
    assert row.tool_name == "demo"
    assert row.risk == "read"
    assert row.decision == "allowed"
    assert row.ok is True
    assert row.run_id == "run-abc"
    assert row.user_id == user.id and row.conversation_id == conv.id
    assert row.arguments == {"n": 7}


@pytest.mark.asyncio
async def test_irreversible_audit_only_van_cho_phep_ghi_risk(db):
    """G2 audit-only: tool IRREVERSIBLE được chạy nhưng bị ghi chú risk đầy đủ."""

    async def dangerous(args):
        return {"ok": True}

    action, _, _ = _mk_executor(db, handlers={"nuke": dangerous})
    policy = action._policy
    assert policy.classify("nuke") == Risk.IRREVERSIBLE       # tool lạ → irreversible
    assert policy.requires_approval(Risk.IRREVERSIBLE) is True  # sẽ cần duyệt ở mode=prompt
    assert policy.allows(Risk.IRREVERSIBLE) is True             # audit-only: vẫn chạy

    log = await action.run("nuke", {})
    assert log.ok is True
    row = db.scalar(select(ToolAudit))
    assert row.risk == "irreversible"
    assert row.decision == "allowed"


# ---------- guard chống lặp ----------

@pytest.mark.asyncio
async def test_loop_guard_chan_khi_lap_qua_nhieu(db):
    calls = {"n": 0}

    async def demo(args):
        calls["n"] += 1
        return {"ok": True}

    action, _, _ = _mk_executor(
        db, handlers={"demo": demo}, guard=LoopGuard(max_repeats=3),
        specs=[ToolSpec(name="demo", description="",
                        parameters={"type": "object", "properties": {}})],
    )

    for _ in range(3):
        assert (await action.run("demo", {"q": 1})).ok is True
    blocked = await action.run("demo", {"q": 1})               # lần 4 → chặn
    assert blocked.ok is False
    assert "loop_guard" in blocked.result
    assert calls["n"] == 3                                     # handler không chạy lần 4

    denied = db.scalar(select(ToolAudit).where(ToolAudit.decision == "denied"))
    assert denied.deny_reason == "loop_guard"
    # 3 lần allowed + 1 lần denied
    assert db.scalar(select(ToolAudit.id).order_by(ToolAudit.id.desc()).limit(1)) is not None
    rows = db.scalars(select(ToolAudit)).all()
    assert len(rows) == 4


@pytest.mark.asyncio
async def test_loop_guard_khong_chan_khac_tham_so(db):
    async def demo(args):
        return {"ok": True}

    action, _, _ = _mk_executor(
        db, handlers={"demo": demo}, guard=LoopGuard(max_repeats=3),
        specs=[ToolSpec(name="demo", description="",
                        parameters={"type": "object", "properties": {}})],
    )
    for i in range(5):
        assert (await action.run("demo", {"q": i})).ok is True   # args khác nhau → không chặn


# ---------- handler lỗi vẫn audit, không crash chat ----------

@pytest.mark.asyncio
async def test_handler_loi_van_audit_ok_false(db):
    async def bad(args):
        raise RuntimeError("nổ")

    action, _, _ = _mk_executor(
        db, handlers={"bad": bad},
        specs=[ToolSpec(name="bad", description="",
                        parameters={"type": "object", "properties": {}})],
    )
    log = await action.run("bad", {})
    assert log.ok is False

    row = db.scalar(select(ToolAudit))
    assert row.ok is False
    assert row.decision == "allowed"        # được phép chạy, bản thân handler lỗi
    assert "nổ" in (row.result_preview or "")


# ---------- tích hợp: chat_service đi qua ActionExecutor, run_id chung ----------

class _ToolCallingProvider(AIProvider):
    async def generate(self, model, system_prompt, history, temperature,
                       tools=None, execute_tool=None):
        log = await execute_tool("web_search", {"query": "x", "max_results": 1})
        return AIResult(reply=f"tool-ok={log.ok}", post_expression="idle",
                        input_tokens=1, output_tokens=1)


def test_chat_di_qua_action_executor_run_id_chung(client, db, monkeypatch):
    async def fake_web_search(args):
        return {"ok": True, "results": [{"title": "T", "url": "https://t.example",
                                         "snippet": "s"}]}

    monkeypatch.setattr(chat_service, "web_search", fake_web_search)
    monkeypatch.setattr(factory, "get_provider",
                        lambda name, api_key=None: _ToolCallingProvider())

    res = client.post("/api/chat", json={"message": "kiểm thử audit"})
    assert res.status_code == 200
    assert res.json()["reply"] == "tool-ok=True"

    audit = db.scalar(select(ToolAudit))
    log = db.scalar(select(UsageLog))
    assert audit is not None and log is not None
    assert audit.tool_name == "web_search"
    assert audit.risk == "read"
    assert audit.run_id is not None
    assert audit.run_id == log.run_id               # cùng run_id với usage_logs
