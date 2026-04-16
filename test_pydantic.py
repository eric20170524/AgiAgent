from pydantic import BaseModel
from typing import Optional

class DeviceModel:
    def __init__(self, id, user_id):
        self.id = id
        self.user_id = user_id

class NanoMateResponse(BaseModel):
    id: str
    user_id: str
    owner_name: Optional[str] = None

    class Config:
        from_attributes = True

db_obj = DeviceModel("123", "user1")
db_obj.owner_name = "test@example.com"

resp = NanoMateResponse.model_validate(db_obj)
print(resp.model_dump())
