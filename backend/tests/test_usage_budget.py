"""WP-06 — pricing · ledger · budget · GET /api/usage/summary."""
from decimal import Decimal

from sqlalchemy import select

from app.db.seed import get_default_user
from app.models import AiModel, AiProvider, UsageLog
from app.services import chat_service
from app.services.providers import factory
from app.services.usage import ledger, pricing
from app.services.usage import budget as usage_budget


def _chat(client, message, conversation_id=None):
    return client.post("/api/chat",
                       json={"conversation_id": conversation_id, "message": message})


# ---------- pricing ----------

def test_estimate_cost_theo_bang_gia():
    # gemini-3.5-flash: 1M in = $0.30, 1M out = $2.50
    cost = pricing.estimate_cost_usd("gemini-3.5-flash", 1_000_000, 1_000_000)
    assert cost == Decimal("2.8")
    # local = 0
    assert pricing.estimate_cost_usd("qwen3:8b", 999_999, 999_999) == Decimal("0")
    # model lạ → mặc định vẫn tính được
    assert pricing.estimate_cost_usd("model-la", 1_000_000, 0) == Decimal("0.5")


# ---------- cost được ghi khi chat ----------

def test_chat_ghi_cost_usd_vao_usage_log(client, db, fake_ai):
    # gemini có key DB → model có giá → cost > 0
    client.put("/api/providers/gemini/key", json={"api_key": "sk-cost-test-1234"})
    gemini = db.scalar(select(AiModel).join(AiProvider)
                       .where(AiProvider.name == "gemini"))
    conv = _chat(client, "tạo phiên").json()["conversation_id"]
    client.patch(f"/api/conversations/{conv}/settings", json={"model_id": gemini.id})
    _chat(client, "hỏi tiếp", conversation_id=conv)

    log = db.scalar(select(UsageLog).order_by(UsageLog.id.desc()).limit(1))
    assert log.cost_usd is not None
    assert log.cost_usd > 0                    # AC: mỗi lượt ghi cost_usd


# ---------- budget ----------

def test_vuong_ngan_sach_ngay_tra_400_va_khong_goi_provider(client, db, monkeypatch):
    user = get_default_user(db)
    model = db.scalar(select(AiModel).join(AiProvider)
                      .where(AiProvider.name == "ollama"))
    # giả sử đã tiêu 5 USD hôm nay
    db.add(UsageLog(user_id=user.id, model_id=model.id,
                    input_tokens=1, output_tokens=1,
                    cost_usd=Decimal("5.0"), status="success"))
    db.commit()

    # ngân sách ngày = 1 USD (như default) — và theo dõi provider KHÔNG bị gọi
    called = {"n": 0}

    def _spy(name, api_key=None):
        called["n"] += 1
        raise AssertionError("provider không được gọi khi vượt budget")

    monkeypatch.setattr(factory, "get_provider", _spy)

    res = _chat(client, "câu hỏi khi hết budget")
    assert res.status_code == 400
    assert "ngân sách" in res.json()["detail"]
    assert called["n"] == 0                    # AC: chặn TRƯỚC khi gọi provider


def test_chua_vuong_ngan_sach_van_chay_binh_thuong(client, db, monkeypatch):
    from app.services.providers.base import AIProvider, AIResult

    class _Ok(AIProvider):
        async def generate(self, *a, **k):
            return AIResult(reply="bình thường", post_expression="idle",
                            input_tokens=1, output_tokens=1)

    monkeypatch.setattr(factory, "get_provider", lambda n, api_key=None: _Ok())
    res = _chat(client, "hỏi gì đó")
    assert res.status_code == 200
    assert res.json()["source"] == "ai"


def test_budget_tat_khi_zero(client, db, monkeypatch):
    """DAILY_BUDGET_USD=0 → tắt kiểm tra (kể cả khi đã tiêu vượt)."""
    user = get_default_user(db)
    model = db.scalar(select(AiModel).join(AiProvider)
                      .where(AiProvider.name == "ollama"))
    db.add(UsageLog(user_id=user.id, model_id=model.id,
                    input_tokens=1, output_tokens=1,
                    cost_usd=Decimal("99.0"), status="success"))
    db.commit()

    from app.core.config import get_settings
    s = get_settings().model_copy(update={"daily_budget_usd": 0.0,
                                          "monthly_budget_usd": 0.0})
    monkeypatch.setattr(usage_budget, "get_settings", lambda: s)
    usage_budget.check_budget(db, user.id)      # không ném


# ---------- ledger + API summary ----------

def test_ledger_spent_since(client, db):
    user = get_default_user(db)
    model = db.scalar(select(AiModel).join(AiProvider)
                      .where(AiProvider.name == "ollama"))
    db.add(UsageLog(user_id=user.id, model_id=model.id,
                    input_tokens=1, output_tokens=1,
                    cost_usd=Decimal("0.25"), status="success"))
    db.commit()
    spent = ledger.spent_since(db, user.id, ledger.since_for("day"))
    assert spent >= Decimal("0.25")


def test_api_usage_summary(client, fake_ai):
    _chat(client, "tạo data cho summary")       # ít nhất 1 lượt
    res = client.get("/api/usage/summary?period=day")
    assert res.status_code == 200
    data = res.json()
    assert data["period"] == "day"
    assert data["requests"] >= 1
    assert data["cost_usd"] >= 0
    assert "budget_daily_usd" in data and "remaining_usd" in data

    res_m = client.get("/api/usage/summary?period=month")
    assert res_m.status_code == 200 and res_m.json()["period"] == "month"

    assert client.get("/api/usage/summary?period=year").status_code == 422
