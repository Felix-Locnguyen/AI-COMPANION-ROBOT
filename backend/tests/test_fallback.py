from app.services.fallback_brain import fallback_reply

HAPPY = "Xin chào! Tôi là Robot Đồng hành AI dạng khối lập phương. Khi tôi trả lời như thế này, miệng của tôi sẽ mở ra và đóng lại nhịp nhàng để bạn dễ dàng theo dõi!"
IDLE = "Tôi vừa hoàn tất quá trình phân tích dữ liệu! Bạn có thể thấy miệng của tôi mở ra đóng lại ngay khi xuất câu trả lời."
SURPRISED = "Ồ, thật thú vị! Miệng nói chuyện trên màn hình đã được kích hoạt đồng bộ với nội dung phản hồi này."


def test_nhanh_vui():
    reply, expr = fallback_reply("xin chào vui quá")
    assert (reply, expr) == (HAPPY, "happy")


def test_nhanh_nghi():
    reply, expr = fallback_reply("hãy nghĩ về ý tưởng")
    assert (reply, expr) == (IDLE, "idle")


def test_nhanh_ngac_nhien():
    reply, expr = fallback_reply("wow bất ngờ quá")
    assert (reply, expr) == (SURPRISED, "surprised")


def test_mac_dinh_echo():
    text = "đây là nội dung khác"
    reply, expr = fallback_reply(text)
    assert expr == "idle"
    assert reply == f'Tôi đã tiếp nhận nội dung: "{text}". Miệng nói chuyện trên màn hình đang mở ra và đóng lại theo nhịp phản hồi.'


def test_giu_nguyen_thu_tu_nhanh():
    # "chào nghĩ" khớp cả nhánh 1 ("chào") lẫn nhánh 2 ("nghĩ") — nhánh 1 phải thắng
    assert fallback_reply("chào nghĩ")[1] == "happy"
    # code gốc dùng toLowerCase() — chữ hoa vẫn khớp
    assert fallback_reply("HELLO VUI")[1] == "happy"
