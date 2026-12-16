"""WP-06 — ledger: truy vấn chi tiêu từ usage_logs (đã ghi cost_usd)."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import UsageLog


def _day_start() -> datetime:
    now = datetime.now().astimezone()
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _month_start() -> datetime:
    now = datetime.now().astimezone()
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def since_for(period: str) -> datetime:
    if period == "day":
        return _day_start()
    if period == "month":
        return _month_start()
    raise ValueError("period phải là 'day' hoặc 'month'")


def spent_since(db: Session, user_id: int, since: datetime) -> Decimal:
    total = db.scalar(
        select(func.coalesce(func.sum(UsageLog.cost_usd), 0))
        .where(UsageLog.user_id == user_id, UsageLog.created_at >= since)
    )
    return Decimal(str(total or 0))


def summary(db: Session, user_id: int, period: str) -> dict:
    """Tổng hợp cho GET /api/usage/summary."""
    since = since_for(period)
    cost, requests, in_tok, out_tok = db.execute(
        select(
            func.coalesce(func.sum(UsageLog.cost_usd), 0),
            func.count(UsageLog.id),
            func.coalesce(func.sum(UsageLog.input_tokens), 0),
            func.coalesce(func.sum(UsageLog.output_tokens), 0),
        ).where(UsageLog.user_id == user_id, UsageLog.created_at >= since)
    ).first()
    errors = db.scalar(
        select(func.count(UsageLog.id)).where(
            UsageLog.user_id == user_id,
            UsageLog.created_at >= since,
            UsageLog.status == "error",
        )
    ) or 0
    return {
        "period": period,
        "since": since.isoformat(),
        "cost_usd": float(Decimal(str(cost or 0))),
        "requests": int(requests or 0),
        "errors": int(errors),
        "input_tokens": int(in_tok or 0),
        "output_tokens": int(out_tok or 0),
    }
