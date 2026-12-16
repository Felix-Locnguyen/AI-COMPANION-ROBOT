"""WP-06 — bảng giá ước lượng USD/1M token theo model.

Số liệu ƯỚC LƯỢNG (tham khảo công bố giá phổ biến 2025-2026) — dùng cho
budget/ledger, không phải hóa đơn chính xác. Model không có trong bảng →
DEFAULT_PRICE.
"""
from decimal import Decimal

# (input USD/1M, output USD/1M)
PRICES: dict[str, tuple[float, float]] = {
    # local — miễn phí
    "qwen3:8b": (0.0, 0.0),
    "llama3.1": (0.0, 0.0),
    # cloud rẻ (fallback G5)
    "gemini-3.5-flash": (0.30, 2.50),
    "gpt-4o-mini": (0.15, 0.60),
    "deepseek-chat": (0.27, 1.10),
    "openai/gpt-oss-120b": (0.10, 0.50),      # Groq-ish ước lượng
    "openai/gpt-oss-20b": (0.05, 0.25),
    # cloud đắt hơn
    "claude-sonnet-5-5": (3.00, 15.00),
    "grok-4.7": (2.00, 10.00),
    "mimo-v2.5-pro": (0.40, 1.60),
}

DEFAULT_PRICE = (0.50, 1.50)                  # model lạ → ước lượng trung bình


def price_per_m(model: str) -> tuple[float, float]:
    return PRICES.get(model, DEFAULT_PRICE)


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> Decimal:
    """cost = in/1M·p_in + out/1M·p_out (USD, làm tròn 6 số thập phân)."""
    p_in, p_out = price_per_m(model)
    cost = (input_tokens / 1_000_000) * p_in + (output_tokens / 1_000_000) * p_out
    return Decimal(str(round(cost, 6)))
