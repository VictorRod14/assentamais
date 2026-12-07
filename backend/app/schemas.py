from datetime import datetime
from pydantic import BaseModel, ConfigDict

class ProductionCreate(BaseModel):
    product_id: int
    quantity: int
    observation: str | None = None
    safety_margin_kg: float = 0
    actual_weight_kg: float | None = None
    operator: str | None = None

class ProductionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    batch_code: str
    quantity: int
    produced_at: datetime
    status: str
