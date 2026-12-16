"""ActionExecutor-lite (WP-01) — cửa sổ thực thi tool DUY NHẤT.

Luồng (port pattern từ Mika core/action/ActionExecutor.kt, rút gọn cho Curb):
  guard → classify risk → (approval) → thực thi → audit.
Lỗi handler tool vẫn trả ToolCallLog cho model (không crash chat) — như
ToolExecutor.execute; khác biệt: MỌI lượt gọi đều được ghi tool_audit.
"""
import time
from typing import Any, Awaitable, Callable

from sqlalchemy.orm import Session

from app.models.tool_audit import ToolAudit
from app.services.agent.approval import ApprovalPolicy
from app.services.agent.guards import LoopGuard
from app.services.tools import ToolCallLog, ToolExecutor


class ActionExecutor:
    def __init__(
        self,
        tools: ToolExecutor,
        db: Session,
        *,
        run_id: str,
        user_id: int,
        conversation_id: int,
        policy: ApprovalPolicy | None = None,
        guard: LoopGuard | None = None,
        recorder=None,              # RunRecorder | None (WP-02) — ghi tool_call/tool_result
    ):
        self._tools = tools
        self._db = db
        self._run_id = run_id
        self._user_id = user_id
        self._conversation_id = conversation_id
        self._policy = policy or ApprovalPolicy(mode="audit")
        self._guard = guard or LoopGuard()
        self._recorder = recorder

    def specs_for_model(self) -> list[dict]:
        return self._tools.specs_for_model()

    @property
    def calls(self):
        """ToolCallLog của ToolExecutor bên trong — _extract_sources dùng."""
        return self._tools.calls

    def as_callback(self) -> Callable[[str, dict], Awaitable[ToolCallLog]]:
        """Đúng chữ ký execute_tool mà provider.generate(generate_stream) mong đợi."""

        async def _callback(name: str, arguments: dict) -> ToolCallLog:
            return await self.run(name, arguments)

        return _callback

    async def run(self, name: str, arguments: dict[str, Any]) -> ToolCallLog:
        risk = self._policy.classify(name)
        if self._recorder is not None:
            self._recorder.record("tool_call", {"name": name, "arguments": arguments})

        blocked = self._guard.before(name, arguments)
        if blocked:
            log = ToolCallLog(
                name=name,
                parameters=arguments,
                result='{"ok": false, "error": "loop_guard", '
                       '"hint": "Bạn đã gọi tool này quá nhiều lần với cùng tham số — dừng và trả lời."}',
                duration_ms=0,
                ok=False,
            )
            self._audit(name, arguments, risk, decision="denied",
                        deny_reason=blocked, log=log)
            self._record_result(name, log)
            return log

        if not self._policy.allows(risk):
            log = ToolCallLog(
                name=name,
                parameters=arguments,
                result='{"ok": false, "error": "not_approved", "hint": "Thao tác cần được duyệt."}',
                duration_ms=0,
                ok=False,
            )
            self._audit(name, arguments, risk, decision="denied",
                        deny_reason="needs_approval", log=log)
            self._record_result(name, log)
            return log

        started = time.monotonic()
        log = await self._tools.execute(name, arguments)
        duration_ms = int((time.monotonic() - started) * 1000)
        self._audit(name, arguments, risk, decision="allowed", log=log,
                    duration_ms=duration_ms)
        self._record_result(name, log)
        return log

    def _record_result(self, name: str, log: ToolCallLog) -> None:
        if self._recorder is not None:
            self._recorder.record("tool_result", {
                "name": name, "ok": log.ok,
                "preview": (log.result or "")[:200],
            })

    def _audit(
        self,
        name: str,
        arguments: dict,
        risk,
        *,
        decision: str,
        log: ToolCallLog,
        deny_reason: str | None = None,
        duration_ms: int | None = None,
    ) -> None:
        self._db.add(ToolAudit(
            run_id=self._run_id,
            user_id=self._user_id,
            conversation_id=self._conversation_id,
            tool_name=name,
            arguments=arguments,
            risk=risk.value,
            decision=decision,
            deny_reason=deny_reason,
            ok=log.ok,
            result_preview=(log.result or "")[:200],
            duration_ms=duration_ms if duration_ms is not None else log.duration_ms,
        ))
        self._db.commit()   # sống sót cả khi lượt chat chết giữa chừng
