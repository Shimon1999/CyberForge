from pydantic import BaseModel

class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class RecordResponse(BaseModel):
    model_config = {"from_attributes": True}
    id: str
    owner_id: str
    diagnosis: str
    insurance_id: str

class RecordUpdateRequest(BaseModel):
    diagnosis: str | None = None
    insurance_id: str | None = None
    treatment_notes: str | None = None
    owner_id: str | None = None
