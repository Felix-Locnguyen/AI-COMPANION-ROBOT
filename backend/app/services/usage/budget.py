"""WP-06 — chặn khi vượt ngân sách ngày/tháng (G5: mặc định $1/ngày, $30/tháng).

Chạy TRƯỚC khi gọi provider — lỗi 400 rõ ràng, KHÔNG âm thầm đổi model rẻ hơn.
"""
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BudgetExceeded
from app.services.usage import ledger


def check_budget(db: Session, user_id: int) -> None:
    """Ném BudgetExceeded nếu đã vượt daily hoặc monthly budget (limit>0 mới bật)."""
    s = get_settings()
    if s.daily_budget_usd > 0:
        spent = ledger.spent_since(db, user_id, ledger.since_for("day"))
        if spent >= Decimal(str(s.daily_budget_usd)):
            raise BudgetExceeded(
                f"Đã vượt ngân sách ngày ({spent:.4f}/{s.daily_budget_usd} USD) — "
                f"hãy thử lại sau hoặc tăng DAILY_BUDGET_USD."
            )
    if s.monthly_budget_usd > 0:
        spent = ledger.spent_since(db, user_id, ledger.since_for("month"))
        if spent >= Decimal(str(s.monthly_budget_usd)):
            raise BudgetExceeded(
                f"Đã vượt ngân sách tháng ({spent:.4f}/{s.monthly_budget_usd} USD) — "
                f"hãy thử lại sau hoặc tăng MONTHLY_BUDGET_USD."
            )
