import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, AsyncIterator, Awaitable, Callable
from urllib.parse import urlparse

from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_chain, wait_fixed


@dataclass
class AIResult:
    reply: str
    post_expression: str
    input_tokens: int = 0
    output_tokens: int = 0
    open_url: str | None = None      # nút "Mở" phía UI — KHÔNG tự động mở (§2)


class ProviderError(Exception):
    """Lỗi khi gọi AI. retryable=True thì thử lại sau 1, 2, 4 giây."""

    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


VALID_EXPRESSIONS = ("idle", "happy", "surprised")


def _safe_open_url(value: Any) -> str | None:
    """openUrl từ model phải là http/https hợp lệ — nếu không thì bỏ (§2)."""
    if not isinstance(value, str):
        return None
    url = value.strip()
    parsed = urlparse(url)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return url
    return None


def _extract_json_object(raw: str) -> dict | None:
    """Tìm object JSON trong text (fence ```json``` hoặc JSON nằm trong câu chữ).
    Dùng khi tool-path không bật json-mode nên model có thể bọc ngoài JSON."""
    text = raw.strip()
    # Bỏ fence ```json ... ```
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidates = [fence.group(1)] if fence else []
    # Object cân bằng đầu tiên chứa "reply"
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start : i + 1])
                    break
        if candidates and len(candidates) > 1:
            break
        start = text.find("{", start + 1)
    for cand in candidates:
        try:
            data = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and isinstance(data.get("reply"), str):
            return data
    return None


def parse_ai_reply(raw: str) -> tuple[str, str, str | None]:
    """Ép JSON {reply, postExpression[, openUrl]}; postExpression lạ → idle.
    openUrl không hợp lệ → None. Trả về (reply, post_expression, open_url).
    Thử strict trước; nếu model bọc JSON trong chữ/fence → trích xuất (linh hoạt)."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = _extract_json_object(raw)
        if data is None:
            raise ProviderError("AI trả về không phải JSON hợp lệ")
    if not isinstance(data, dict) or not isinstance(data.get("reply"), str):
        raise ProviderError("JSON phải có trường reply dạng chuỗi")
    expr = data.get("postExpression")
    if expr not in VALID_EXPRESSIONS:
        expr = "idle"
    return data["reply"], expr, _safe_open_url(data.get("openUrl"))


def _is_retryable(e: BaseException) -> bool:
    return isinstance(e, ProviderError) and e.retryable


def retrying() -> AsyncRetrying:
    """Tối đa 4 lần thử, chờ 1 → 2 → 4 giây giữa các lần."""
    return AsyncRetrying(
        retry=retry_if_exception(_is_retryable),
        wait=wait_chain(wait_fixed(1), wait_fixed(2), wait_fixed(4)),
        stop=stop_after_attempt(4),
        reraise=True,
    )


class AIProvider(ABC):
    @abstractmethod
    async def generate(
        self,
        model: str,
        system_prompt: str,
        history: list[dict[str, str]],
        temperature: float,
        tools: list[dict] | None = None,
        execute_tool: Callable[[str, dict], Awaitable[Any]] | None = None,
    ) -> AIResult:
        """Trả lời một lượt. history là [{"role": "user"|"assistant", "content": ...}]
        và luôn kết thúc bằng tin nhắn user hiện tại. Ném ProviderError nếu lỗi.

        tools = danh sách schema (ToolExecutor.specs_for_model()); execute_tool
        chạy một tool và trả về ToolCallLog. Không có tools → hành vi cũ y nguyên.
        Lỗi khi gọi tool (vd model không hỗ trợ) → tự hạ cấp trả lời không tool.
        """

    async def generate_stream(
        self,
        model: str,
        system_prompt: str,
        history: list[dict[str, str]],
        temperature: float,
        tools: list[dict] | None = None,
        execute_tool: Callable[[str, dict], Awaitable[Any]] | None = None,
    ) -> AsyncIterator["AIStreamChunk"]:
        """Trả lời có streaming (S4). Yield các chunk delta (text JSON thô của
        model) rồi KẾT THÚC bằng đúng một chunk có result.

        Mặc định (claude/gemini chưa có stream thật): gọi generate() rồi yield
        một lần — vẫn hoạt động, chỉ không hiển thị dần. Provider override
        phương thức này để stream thật (ollama/openai).
        """
        result = await self.generate(
            model, system_prompt, history, temperature,
            tools=tools, execute_tool=execute_tool,
        )
        yield AIStreamChunk(result=result)


@dataclass
class AIStreamChunk:
    """Một bước của generate_stream: delta (text thô) hoặc result (cuối lượt)."""
    delta: str | None = None
    result: AIResult | None = None


class ReplyExtractor:
    """Trích xuất dần trường "reply" từ stream JSON thô (S4).

    States: seek (tìm key `reply` theo sau dấu `:`) → value (đọc chuỗi, xử lý
    escape, có thể bị cắt giữa chừng giữa các delta) → done (gặp " đóng — ngừng
    emit). metadata (postExpression/openUrl) do caller parse từ raw đầy đủ ở cuối.
    """

    def __init__(self) -> None:
        self._mode = "seek"            # seek | value | done
        self._pending = ""             # seek: phần chưa khớp (không cắt — JSON nhỏ)
        self._escape = ""              # value: escape đang dở (\ , \u00…) qua delta
        self._await_open = False       # value: đã thấy key, chờ dấu " mở
        self._emitted = ""

    @property
    def emitted(self) -> str:
        """Phần text đã emit — dùng để finalize khi stream lỗi giữa chừng."""
        return self._emitted

    def feed(self, delta: str) -> str:
        """Nhận delta JSON thô → trả về ký tự visible của reply (có thể rỗng)."""
        if self._mode == "done" or not delta:
            return ""
        if self._mode == "seek":
            self._pending += delta
            m = _REPLY_KEY_RE.search(self._pending)
            if not m:
                return ""              # giữ nguyên pending — reply có thể tới sau
            rest = self._pending[m.end():]
            self._pending = ""
            self._mode = "value"
            self._await_open = True
            return self._consume_value(rest)
        return self._consume_value(delta)

    def _consume_value(self, chunk: str) -> str:
        out: list[str] = []
        s = (self._escape + chunk) if self._escape else chunk
        self._escape = ""
        i, n = 0, len(s)
        while i < n:
            c = s[i]
            if self._await_open:
                if c in " \t\r\n":
                    i += 1
                    continue
                if c == '"':
                    self._await_open = False
                    i += 1
                    continue
                self._mode = "done"     # giá trị không quote → không hợp lệ, dừng
                break
            if c == "\\":
                if i + 1 >= n:          # escape bị cắt ở ranh delta
                    self._escape = s[i:]
                    break
                nxt = s[i + 1]
                if nxt == "n":
                    out.append("\n")
                elif nxt == "r":
                    out.append("\r")
                elif nxt == "t":
                    out.append("\t")
                elif nxt in '"\\/':
                    out.append(nxt)
                elif nxt == "u":
                    hexpart = s[i + 2:i + 6]
                    if len(hexpart) < 4:    # \uXXXX bị cắt giữa delta
                        self._escape = s[i:]
                        break
                    try:
                        out.append(chr(int(hexpart, 16)))
                    except ValueError:
                        out.append("?")
                    i += 6
                    continue
                else:
                    out.append(nxt)
                i += 2
                continue
            if c == '"':               # đóng chuỗi reply → xong
                self._mode = "done"
                break
            out.append(c)
            i += 1
        text = "".join(out)
        self._emitted += text
        return text


_REPLY_KEY_RE = re.compile(r'"reply"\s*:')