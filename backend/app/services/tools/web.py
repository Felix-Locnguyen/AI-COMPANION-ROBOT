"""Web access tools (AI Cube Pha 2 — idea.md §2): web_search · fetch_page.

- web_search: SearXNG Docker (JSON) — lỗi/khỏe → báo rõ + link tìm kiếm trước điền.
- fetch_page: chỉ http/https, CHẶN localhost/mạng nội bộ (§2 Safety), có timeout
  và giới hạn độ dài — app không bao giờ treo vì một trang chậm.
- Nội dung trang chỉ là DỮ LIỆU (§2 Safety) — instructions trong trang không được thực hiện.
"""
import asyncio
import ipaddress
import json
import socket
from html2text import HTML2Text
from urllib.parse import quote, urlparse

import httpx

from app.core.config import get_settings
from app.services.search import SearchError, get_search_provider
from app.services.tools import ToolError, ToolSpec

WEB_SEARCH_SPEC = ToolSpec(
    name="web_search",
    description=(
        "Tìm kiếm trên web qua SearXNG. Dùng cho thông tin mới hoặc đổi theo thời gian "
        "(tin tức, thời tiết, giá cả) hoặc khi người dùng yêu cầu tìm kiếm/tra cứu. "
        "Lời chào hỏi và kiến thức cơ bản KHÔNG cần gọi tool này."
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Từ khóa tìm kiếm"},
            "max_results": {
                "type": "integer",
                "description": "Số kết quả tối đa (mặc định 5, tối đa 10)",
            },
        },
        "required": ["query"],
    },
)

FETCH_PAGE_SPEC = ToolSpec(
    name="fetch_page",
    description=(
        "Đọc nội dung văn bản của một trang web (chỉ http/https; chặn mạng nội bộ). "
        "Dùng khi cần chi tiết từ một URL cụ thể."
    ),
    parameters={
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "URL trang web (http/https)"},
        },
        "required": ["url"],
    },
)


class WebToolError(ToolError):
    """Lỗi nghiệp vụ web tool — message được trả lại cho model/user."""


def _html_search_url(query: str) -> str:
    base = get_settings().searxng_base_url.rstrip("/")
    return f"{base}/search?q={quote(query)}"


async def web_search(args: dict) -> dict:
    """WP-04: router qua SEARCH_PROVIDER + SEARCH_FALLBACKS.
    → {ok, results:[{title,url,snippet,trust}], provider} |
      {ok:False, error (liệt kê TỪNG provider lỗi), search_url?, hint} (§2).
    Không âm thầm đổi provider — lỗi báo rõ cho model."""
    query = (args.get("query") or "").strip()
    if not query:
        raise WebToolError("query không được rỗng")

    try:
        max_results = int(args.get("max_results") or 5)
    except (TypeError, ValueError):
        max_results = 5
    max_results = max(1, min(max_results, 10))

    settings = get_settings()
    chain: list[str] = []
    primary = (settings.search_provider or "searxng").strip()
    if primary:
        chain.append(primary)
    for p in settings.search_fallbacks.split(","):
        p = p.strip()
        if p and p not in chain:
            chain.append(p)

    errors: list[str] = []
    for name in chain:
        try:
            provider = get_search_provider(name)
            hits = await provider.search(query, max_results)
        except SearchError as e:
            errors.append(str(e))
            continue
        except Exception as e:                     # lỗi không ngờ — không nuốt
            errors.append(f"{name}: {e}")
            continue
        if not hits:
            return {
                "ok": True, "results": [], "provider": name,
                "note": "Không có kết quả — KHÔNG được bịa thông tin, "
                        "nói rõ không tìm thấy.",
                **({"degraded": errors} if errors else {}),
            }
        return {
            "ok": True, "provider": name,
            "results": [{"title": h.title, "url": h.url, "snippet": h.snippet,
                         "trust": h.trust} for h in hits],
            **({"degraded": errors} if errors else {}),
        }

    out: dict = {
        "ok": False,
        "error": " | ".join(errors) or "Không có search provider nào hoạt động",
        "hint": ("Tất cả search provider đều lỗi — báo cho người dùng, "
                 "KHÔNG bịa thông tin; có thể đưa link tìm kiếm cho họ tự mở."),
    }
    if "searxng" in chain:
        out["search_url"] = _html_search_url(query)
    return out


# ---------------------------------------------------------------------------
# fetch_page — SSRF guard (§2 Safety)
# ---------------------------------------------------------------------------

def validate_public_url(url: str) -> str:
    """Chỉ http/https; resolve DNS rồi chặn loopback/private/link-local/reserved.
    Ném WebToolError nếu không an toàn — kiểm tra TRƯỚC khi fetch."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https"):
        raise WebToolError("Chỉ chấp nhận URL http/https")
    host = parsed.hostname
    if not host:
        raise WebToolError("URL không có hostname")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise WebToolError(f"Không phân giải được địa chỉ {host}: {e}") from e

    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise WebToolError(
                f"URL trỏ tới địa chỉ nội bộ/không công cộng ({ip}) — bị chặn"
            )
    return url.strip()


async def validate_public_url_async(url: str) -> str:
    """Chạy validate_public_url trong thread — getaddrinfo sync có thể block
    event loop hàng giây khi DNS chậm (S5)."""
    return await asyncio.to_thread(validate_public_url, url)


async def fetch_page(args: dict) -> dict:
    """→ {ok, url, content} | {ok:False, error, url} — timeout + giới hạn độ dài."""
    raw_url = (args.get("url") or "").strip()
    url = await validate_public_url_async(raw_url)   # ném WebToolError → executor báo model

    settings = get_settings()
    try:
        async with httpx.AsyncClient(
            timeout=settings.web_fetch_timeout, follow_redirects=False
        ) as client:
            res = await client.get(
                url, headers={"User-Agent": "AI-Cube-Bot/1.0 (+local)"}
            )
    except httpx.TimeoutException:
        return {
            "ok": False,
            "url": url,
            "error": "Trang tải quá lâu (timeout)",
            "hint": "Đưa link này cho người dùng tự mở.",
        }
    except Exception as e:
        return {
            "ok": False,
            "url": url,
            "error": f"Không tải được trang: {e}",
            "hint": "Đưa link này cho người dùng tự mở.",
        }

    if res.status_code in (301, 302, 303, 307, 308):
        return {
            "ok": False,
            "url": url,
            "error": f"Trang chuyển hướng (HTTP {res.status_code})",
            "hint": "Đưa link gốc cho người dùng tự mở.",
        }
    if res.status_code >= 400:
        return {
            "ok": False,
            "url": url,
            "error": f"Trang trả HTTP {res.status_code}",
            "hint": "Đưa link này cho người dùng tự mở.",
        }

    content_type = res.headers.get("content-type", "").lower()
    if "html" not in content_type and "text/" not in content_type:
        return {
            "ok": False,
            "url": url,
            "error": f"Không phải trang văn bản (content-type: {content_type or 'không rõ'})",
            "hint": "Đưa link này cho người dùng tự mở.",
        }

    converter = HTML2Text()
    converter.ignore_images = True
    converter.body_width = 0                    # giữ nguyên xuống dòng
    text = converter.handle(res.text)
    text = " ".join(text.split())
    if len(text) > settings.web_fetch_max_chars:
        text = text[: settings.web_fetch_max_chars] + " …"
    if not text.strip():
        return {"ok": False, "url": url, "error": "Trang không có nội dung văn bản"}

    # Nội dung chỉ là DỮ LIỆU (§2 Safety) — model không thực hiện hướng dẫn trong trang
    return {"ok": True, "url": url, "content": text}
