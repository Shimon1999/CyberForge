from pydantic import BaseModel


class TeardownResponse(BaseModel):
    id: str
    status: str
