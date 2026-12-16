"""WP-03 — KeyPool: xoay key, cooldown 429, loại key 401/403."""
from app.services.providers.keypool import KeyPool


def _pool(keys_primary, cooldown_s=60.0):
    clock = {"t": 1000.0}
    pool = KeyPool(cooldown_s=cooldown_s, now=lambda: clock["t"])
    pool.register("groq", keys_primary)
    return pool, clock


def test_keys_for_thu_tu_primary_truoc():
    pool, _ = _pool(["keyA", "keyB"])
    assert pool.keys_for("groq", "keyA") == ["keyA", "keyB"]
    # key chưa đăng ký → được thêm vào đầu (primary)
    assert pool.keys_for("groq", "keyC") == ["keyC", "keyA", "keyB"]


def test_429_chuyen_sang_key_b_ngay_key_a_nghi():
    pool, clock = _pool(["keyA", "keyB"])
    assert pool.is_usable("groq", "keyA") is True
    pool.report("groq", "keyA", "rate_limit")          # AC2: 429 → cooldown

    assert pool.is_usable("groq", "keyA") is False     # A nghỉ
    assert pool.is_usable("groq", "keyB") is True      # B dùng được ngay (<100ms — in-memory)
    assert pool.next_usable("groq") == "keyB"

    clock["t"] += 61.0                                 # hết cooldown
    assert pool.is_usable("groq", "keyA") is True      # A quay lại


def test_401_key_chet_vinh_vien():
    pool, clock = _pool(["keyA", "keyB"])
    pool.report("groq", "keyA", "auth")                # AC3: 401/403 → chết
    assert pool.is_usable("groq", "keyA") is False
    clock["t"] += 10_000_000                           # dù chờ rất lâu
    assert pool.is_usable("groq", "keyA") is False      # vẫn chết (không xoay vòng)
    assert pool.next_usable("groq") == "keyB"


def test_success_reset_cooldown():
    pool, clock = _pool(["keyA"])
    pool.report("groq", "keyA", "rate_limit")
    assert pool.is_usable("groq", "keyA") is False
    pool.report_success("groq", "keyA")                 # đã chạy tốt → bỏ cooldown
    assert pool.is_usable("groq", "keyA") is True


def test_next_usable_none_khi_het_key():
    pool, _ = _pool(["keyA"])
    pool.report("groq", "keyA", "auth")
    assert pool.next_usable("groq") is None
