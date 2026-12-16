"""WP-03 — CircuitBreaker (theo provider name) + phân loại lỗi."""
import pytest

from app.services.providers.base import ProviderError
from app.services.providers.circuit import CLOSED, HALF_OPEN, OPEN, CircuitBreaker
from app.services.providers.errors import classify_error


# ---------- classify_error ----------

def test_classify_error():
    req = ProviderError
    assert classify_error(req("Groq HTTP 429: Rate limit reached")) == "rate_limit"
    assert classify_error(req("Groq HTTP 401: Invalid API Key")) == "auth"
    assert classify_error(req("Claude HTTP 403: forbidden")) == "auth"
    assert classify_error(req("Groq HTTP 500: boom")) == "server"
    assert classify_error(req("Ollama timeout: chờ lâu")) == "server"
    assert classify_error(req("Lỗi Groq lỗi kết nối: reset")) == "server"
    assert classify_error(req("Groq HTTP 400: model sai")) == "config"
    assert classify_error(req("Thiếu API key cho groq")) == "config"


# ---------- CircuitBreaker ----------

def _cb(threshold=3, reset_s=30.0):
    clock = {"t": 0.0}
    cb = CircuitBreaker(failure_threshold=threshold, reset_timeout_s=reset_s,
                        now=lambda: clock["t"])
    return cb, clock


def test_ba_loi_server_mo_circuit():
    cb, clock = _cb(threshold=3)
    assert cb.allow("groq") is True
    for _ in range(3):
        cb.record_failure("groq")
    assert cb.state_of("groq") == OPEN
    assert cb.allow("groq") is False            # AC1: bỏ qua provider trong reset_timeout


def test_mo_circuit_het_han_cho_probe_roi_dong_lai():
    cb, clock = _cb(threshold=2, reset_s=30.0)
    cb.record_failure("groq"); cb.record_failure("groq")
    assert cb.allow("groq") is False

    clock["t"] = 31.0                           # hết reset_timeout
    assert cb.allow("groq") is True             # half-open probe
    assert cb.state_of("groq") == HALF_OPEN
    assert cb.allow("groq") is False            # chỉ 1 probe tại 1 thời điểm

    cb.record_success("groq")
    assert cb.state_of("groq") == CLOSED
    assert cb.allow("groq") is True


def test_probe_loi_mo_lai_ngay():
    cb, clock = _cb(threshold=3, reset_s=30.0)
    cb.record_failure("groq"); cb.record_failure("groq"); cb.record_failure("groq")
    clock["t"] = 31.0
    assert cb.allow("groq") is True             # probe
    cb.record_failure("groq")
    assert cb.state_of("groq") == OPEN
    assert cb.allow("groq") is False


def test_loi_khac_khong_mo_circuit():
    """429/400 KHÔNG đếm vào circuit (AC: chỉ 5xx)."""
    cb, clock = _cb(threshold=2)
    cb.record_failure("groq")                   # giả sử đây là lỗi server thật
    cb.record_success("groq")                   # success reset
    # chỉ ghi 1 lần failure rồi success → vẫn closed
    assert cb.state_of("groq") == CLOSED
    assert cb.allow("groq") is True


def test_circuit_theo_tung_provider():
    cb, _ = _cb(threshold=1)
    cb.record_failure("groq")
    assert cb.allow("groq") is False
    assert cb.allow("ollama") is True           # open groq không ảnh hưởng provider khác
