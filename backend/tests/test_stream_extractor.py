"""S4 — ReplyExtractor: trích dần trường reply từ stream JSON thô."""
from app.services.providers.base import ReplyExtractor


def _feed_all(extractor: ReplyExtractor, chunks: list[str]) -> str:
    return "".join(extractor.feed(c) for c in chunks)


def test_reply_dau_tien_khong_escape():
    ex = ReplyExtractor()
    out = _feed_all(ex, ['{"reply": "Xin chào', ' bạn!", "postExpression": "happy"}'])
    assert out == "Xin chào bạn!"
    assert ex.emitted == "Xin chào bạn!"
    assert ex.feed('{"reply": "không nên thấy"}') == ""   # done → ngừng emit


def test_escape_bi_cat_giua_two_delta():
    ex = ReplyExtractor()
    assert ex.feed('{"reply": "a\\') == "a"             # 'a' emit ngay; escape dở dang giữ lại
    assert ex.feed('nb"') == "\nb"                      # nối \ + n → xuống dòng
    assert ex.emitted == "a\nb"


def test_escape_unicode_bi_cat():
    ex = ReplyExtractor()
    assert ex.feed('{"reply": "\\u00') == ""
    assert ex.feed('41!"') == "A!"                      # \u00 | 41 → 'A' rồi '!'
    assert ex.emitted == "A!"


def test_unicode_hoan_chinh():
    ex = ReplyExtractor()
    out = _feed_all(ex, ['{"reply": "A\\u0042', 'C"}'])
    assert out == "ABC"


def test_nhay_keo_dau_quotation_ben_trong():
    ex = ReplyExtractor()
    out = _feed_all(ex, ['{"reply": "nói \\"xin chào\\"" }'])
    assert out == 'nói "xin chào"'


def test_khong_nham_chan_voi_reply_gia():
    # chuỗi value chứa chuỗi "reply" đã escape → không khớp seek
    ex = ReplyExtractor()
    out = _feed_all(ex, ['{"reply": "ghi \\"reply\\" vào đây", "postExpression": "idle"}'])
    assert out == 'ghi "reply" vào đây'


def test_fence_json():
    ex = ReplyExtractor()
    out = _feed_all(ex, ['```json\n{"reply": "chào", "postExpression": "idle"}\n```'])
    assert out == "chào"


def test_reply_sau_postExpression():
    ex = ReplyExtractor()
    out = _feed_all(ex, ['{"postExpression": "happy", "reply": "cuối cùng"}'])
    assert out == "cuối cùng"


def test_khong_co_reply_ket_thuc_rong():
    ex = ReplyExtractor()
    assert _feed_all(ex, ["chỉ là text thường, không JSON"]) == ""
    assert ex.emitted == ""


def test_ws_sau_key_roi_mo_quote():
    ex = ReplyExtractor()
    out = _feed_all(ex, ['{"reply"  :\n  "có khoảng trắng"}'])
    assert out == "có khoảng trắng"


def test_value_rong():
    ex = ReplyExtractor()
    assert _feed_all(ex, ['{"reply": "", "postExpression": "idle"}']) == ""
    assert ex.emitted == ""
