def fallback_reply(user_text: str) -> tuple[str, str]:
    """Trả lời giả lập khi AI lỗi. Chuyển từ localSimulatorBrain trong code.html —
    giữ nguyên từ khóa, thứ tự và câu trả lời.
    Hàm thuần: không gọi mạng, không truy cập database."""
    lower = user_text.lower()
    if "vui" in lower or "cười" in lower or "chào" in lower or "giới thiệu" in lower:
        return (
            "Xin chào! Tôi là Robot Đồng hành AI dạng khối lập phương. Khi tôi trả lời như thế này, miệng của tôi sẽ mở ra và đóng lại nhịp nhàng để bạn dễ dàng theo dõi!",
            "happy",
        )
    if "nghĩ" in lower or "ý tưởng" in lower or "tính" in lower:
        return (
            "Tôi vừa hoàn tất quá trình phân tích dữ liệu! Bạn có thể thấy miệng của tôi mở ra đóng lại ngay khi xuất câu trả lời.",
            "idle",
        )
    if "ngạc nhiên" in lower or "bất ngờ" in lower or "wow" in lower:
        return (
            "Ồ, thật thú vị! Miệng nói chuyện trên màn hình đã được kích hoạt đồng bộ với nội dung phản hồi này.",
            "surprised",
        )
    return (
        f'Tôi đã tiếp nhận nội dung: "{user_text}". Miệng nói chuyện trên màn hình đang mở ra và đóng lại theo nhịp phản hồi.',
        "idle",
    )
