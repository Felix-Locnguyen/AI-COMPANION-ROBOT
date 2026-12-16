"""Phân loại rủi ro tool + chính sách approval (WP-01).

Audit-only (G2): mọi tool được phép chạy nhưng được ghi risk đầy đủ.
mode="prompt" (chờ UI Cho phép/Từ chối — T1.3) giữ chỗ, chưa bật.
"""
from enum import Enum


class Risk(str, Enum):
    READ = "read"                 # chỉ đọc (web_search)
    WRITE = "write"               # thao tác ngoài nhưng không nguy hiểm (fetch_page)
    IRREVERSIBLE = "irreversible"  # không thể đảo: gửi tiền, gọi điện, xóa…


# Tool chưa liệt kê → IRREVERSIBLE (an toàn mặc định: được ghi chú + soi kỹ)
RISK_BY_TOOL: dict[str, Risk] = {
    "web_search": Risk.READ,
    "fetch_page": Risk.WRITE,
}


class ApprovalPolicy:
    """mode='audit'  → cho phép tất cả, ghi risk (mặc định hiện tại, G2).
    mode='prompt'  → tool IRREVERSIBLE phải được duyệt (T1.3 — chưa bật).
    """

    def __init__(self, mode: str = "audit"):
        if mode not in ("audit", "prompt"):
            raise ValueError(f"approval mode không hợp lệ: {mode}")
        self.mode = mode

    def classify(self, tool_name: str) -> Risk:
        return RISK_BY_TOOL.get(tool_name, Risk.IRREVERSIBLE)

    def requires_approval(self, risk: Risk) -> bool:
        return risk == Risk.IRREVERSIBLE

    def allows(self, risk: Risk) -> bool:
        """Audit-only: luôn True. Prompt mode: chỉ True khi không cần duyệt."""
        return self.mode == "audit" or not self.requires_approval(risk)
