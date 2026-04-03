from pydantic import BaseModel

class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class OrderResponse(BaseModel):
    model_config = {"from_attributes": True}
    id: str
    owner_id: str
    total: float
    status: str

class OrderUpdateRequest(BaseModel):
    total: float | None = None
    status: str | None = None
    promo_code: str | None = None
    owner_id: str | None = None
