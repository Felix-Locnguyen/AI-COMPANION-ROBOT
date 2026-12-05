class NotFoundError(Exception):
    """Không tìm thấy tài nguyên → 404."""

    def __init__(self, detail: str = "Không tìm thấy tài nguyên"):
        super().__init__(detail)
        self.detail = detail


class ModelUnavailableError(Exception):
    """Model không dùng được → 400."""

    def __init__(self, detail: str = "Model không khả dụng"):
        super().__init__(detail)
        self.detail = detail
