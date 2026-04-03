from pydantic import BaseModel

class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class AccountResponse(BaseModel):
    model_config = {"from_attributes": True}
    id: str
    owner_id: str
    balance: float
    currency: str

class AccountUpdateRequest(BaseModel):
    balance: float | None = None
    currency: str | None = None
    internal_credit_score: int | None = None
    ssn_last4: str | None = None
    owner_id: str | None = None
