"""Tool-calling foundation (AI Cube Pha 1 — §4).

- ToolSpec: mô tả tool tường minh (name, description, JSON schema tham số).
- validate_tool_arguments: kiểm tra tham số TRƯỚC khi chạy → lỗi rõ ràng.
- ToolExecutor: chạy handler, đo thời gian, ghi log mỗi lượt
  (name · parameters · result · execution time — §4).
"""
import inspect
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger("app.tools")

MAX_RESULT_CHARS = 4000      # cắt result trả model/log nếu quá dài
MAX_TOOL_ROUNDS = 6          # số vòng lặp tool tối đa trong một lượt chat


class ToolError(Exception):
    """Lỗi liên quan tool (validation / không tồn tại / chạy lỗi)."""


class ToolNotFoundError(ToolError):
    pass


class ToolValidationError(ToolError):
    pass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any] = field(default_factory=lambda: {"type": "object", "properties": {}})

    def to_openai_schema(self) -> dict:
        """Định dạng function-calling dùng chung (OpenAI-compatible / Ollama)."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass
class ToolCallLog:
    """Kết quả một lượt gọi tool — vừa trả model vừa để log/test (§4)."""
    name: str
    parameters: dict[str, Any]
    result: str
    duration_ms: int
    ok: bool
    error: str | None = None


# ---------------------------------------------------------------------------
# Kiểm tra tham số (JSON-schema lược giản: type / required / enum / nested)
# ---------------------------------------------------------------------------

_TYPE_MAP = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
}


def _type_ok(expected: str, value: Any) -> bool:
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    py = _TYPE_MAP.get(expected)
    if py is None:
        return True                       # type lạ → bỏ qua (không chặn schema mở)
    if expected == "boolean":
        return isinstance(value, bool)
    return isinstance(value, py)


def _validate_schema(schema: dict, value: Any, path: str, errors: list[str]) -> None:
    where = path or "tham số"

    enum = schema.get("enum")
    if enum is not None and value not in enum:
        errors.append(f"{where} phải là một trong {enum}")
        return

    expected = schema.get("type")
    if expected and not _type_ok(expected, value):
        errors.append(f"{where} phải là kiểu {expected} (nhận {type(value).__name__})")
        return

    if expected == "object" or (expected is None and isinstance(value, dict)):
        props = schema.get("properties", {})
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"thiếu tham số bắt buộc '{req}'")
        for key, sub in props.items():
            if key in value:
                _validate_schema(sub, value[key], f"tham số '{key}'", errors)

    if expected == "array" and isinstance(value, list):
        items = schema.get("items")
        if items:
            for i, item in enumerate(value):
                _validate_schema(items, item, f"phần tử [{i}]", errors)


def validate_tool_arguments(spec: ToolSpec, arguments: dict | None) -> dict:
    """Ném ToolValidationError với thông báo rõ ràng nếu tham số không hợp lệ."""
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ToolValidationError(
            f"Tool '{spec.name}': tham số phải là object, nhận {type(arguments).__name__}"
        )
    errors: list[str] = []
    _validate_schema(spec.parameters, arguments, "", errors)
    if errors:
        raise ToolValidationError(
            f"Tool '{spec.name}' nhận tham số không hợp lệ: " + "; ".join(errors)
        )
    return arguments


# ---------------------------------------------------------------------------
# Executor
# ---------------------------------------------------------------------------

def _dump(value: Any) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = str(value)
    return text if len(text) <= MAX_RESULT_CHARS else text[:MAX_RESULT_CHARS] + "…"


class ToolExecutor:
    """Sở hữu specs + handlers; execute() validate → chạy → đo → log (§4)."""

    def __init__(self, specs: list[ToolSpec], handlers: dict[str, Callable[..., Any]]):
        self._specs = {s.name: s for s in specs}
        missing = set(self._specs) - set(handlers)
        if missing:
            raise ToolError(f"Thiếu handler cho tool: {', '.join(sorted(missing))}")
        extra = set(handlers) - set(self._specs)
        if extra:
            raise ToolError(f"Handler không có ToolSpec: {', '.join(sorted(extra))}")
        self._handlers = handlers
        self.calls: list[ToolCallLog] = []   # lịch sử trong phiên (test/debug)

    def specs_for_model(self) -> list[dict]:
        return [s.to_openai_schema() for s in self._specs.values()]

    async def execute(self, name: str, arguments: dict | None) -> ToolCallLog:
        started = time.monotonic()
        args = arguments or {}
        try:
            spec = self._specs.get(name)
            if spec is None:
                raise ToolNotFoundError(f"Tool '{name}' không tồn tại")
            validate_tool_arguments(spec, args)
            handler = self._handlers[name]
            raw = handler(args)
            if inspect.isawaitable(raw):
                raw = await raw
            result = _dump(raw)
            log = ToolCallLog(
                name=name, parameters=args, result=result,
                duration_ms=int((time.monotonic() - started) * 1000), ok=True,
            )
        except ToolError as e:
            log = ToolCallLog(
                name=name, parameters=args, result=str(e),
                duration_ms=int((time.monotonic() - started) * 1000),
                ok=False, error=str(e),
            )
        except Exception as e:              # lỗi handler → báo model, không nổ chat
            message = f"Tool '{name}' lỗi khi chạy: {e}"
            log = ToolCallLog(
                name=name, parameters=args, result=message,
                duration_ms=int((time.monotonic() - started) * 1000),
                ok=False, error=message,
            )

        self.calls.append(log)
        logger.info(
            "tool_call name=%s parameters=%s result=%.400s duration_ms=%d ok=%s",
            log.name, _dump(log.parameters), log.result, log.duration_ms, log.ok,
        )
        return log
