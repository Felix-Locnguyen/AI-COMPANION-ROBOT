"""WP-06 — usage summary: GET /api/usage/summary?period=day|month."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.seed import get_default_user
from app.db.session import get_db
from app.services.usage import ledger

router = APIRouter()


@router.get("/usage/summary")
def usage_summary(period: str = "day", db: Session = Depends(get_db)):
    """Tổng hợp chi tiêu/lượt theo ngày hoặc tháng (G5: kèm ngân sách còn lại)."""
    if period not in ("day", "month"):
        raise HTTPException(status_code=422, detail="period phải là 'day' hoặc 'month'")
    user = get_default_user(db)
    out = ledger.summary(db, user.id, period)
    s = get_settings()
    out["budget_daily_usd"] = s.daily_budget_usd
    out["budget_monthly_usd"] = s.monthly_budget_usd
    if period == "day" and s.daily_budget_usd > 0:
        out["remaining_usd"] = round(max(0.0, s.daily_budget_usd - out["cost_usd"]), 6)
    if period == "month" and s.monthly_budget_usd > 0:
        out["remaining_usd"] = round(max(0.0, s.monthly_budget_usd - out["cost_usd"]), 6)
    return out
