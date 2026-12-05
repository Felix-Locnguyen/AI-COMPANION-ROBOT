from pydantic import BaseModel, field_validator


class ProviderOut(BaseModel):
    name: str
    display_name: str
    configured: bool          # sẵn sàng dùng (có key hoặc base_url)
    key_mask: str | None      # "••••abcd" — không bao giờ trả key đầy đủ
    is_default: bool          # provider mặc định của hệ thống


class KeyIn(BaseModel):
    api_key: str

    @field_validator("api_key")
    @classmethod
    def _validate_key(cls, v: str) -> str:
        key = v.strip()
        if not key:
            raise ValueError("api_key không được rỗng")
        if any(ch.isspace() for ch in key):
            raise ValueError("api_key không được chứa khoảng trắng")
        if len(key) < 8:
            raise ValueError("api_key quá ngắn (tối thiểu 8 ký tự)")
        return key
