from datetime import datetime
from zoneinfo import ZoneInfo
from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

def local_now():return datetime.now(ZoneInfo('America/Sao_Paulo')).replace(tzinfo=None)

class User(Base):
    __tablename__='users'
    id:Mapped[int]=mapped_column(primary_key=True)
    username:Mapped[str]=mapped_column(String(80),unique=True,nullable=False)
    password_hash:Mapped[str]=mapped_column(String(255),nullable=False)
    role:Mapped[str]=mapped_column(String(30),default='producao')
    active:Mapped[bool]=mapped_column(Boolean,default=True)
    must_change_password:Mapped[bool]=mapped_column(Boolean,default=True)

class Product(Base):
    __tablename__='products'
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(180),nullable=False)
    code:Mapped[str|None]=mapped_column(String(60),unique=True)
    package_weight:Mapped[float|None]=mapped_column(Float)
    stock:Mapped[int]=mapped_column(Integer,default=0)
    minimum_stock:Mapped[int]=mapped_column(Integer,default=0)
    unit:Mapped[str]=mapped_column(String(20),default='sacos')
    active:Mapped[bool]=mapped_column(Boolean,default=True)

class Supplier(Base):
    __tablename__='suppliers'
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(160),nullable=False)
    document:Mapped[str|None]=mapped_column(String(40))
    phone:Mapped[str|None]=mapped_column(String(40))
    notes:Mapped[str|None]=mapped_column(Text)

class RawMaterial(Base):
    __tablename__='raw_materials'
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(160),nullable=False)
    code:Mapped[str|None]=mapped_column(String(60))
    unit:Mapped[str]=mapped_column(String(20),default='kg')
    current_stock:Mapped[float]=mapped_column(Float,default=0)
    minimum_stock:Mapped[float]=mapped_column(Float,default=0)
    brand:Mapped[str|None]=mapped_column(String(120))
    category:Mapped[str]=mapped_column(String(60),default='insumo')

class RecipeItem(Base):
    __tablename__='recipe_items'
    id:Mapped[int]=mapped_column(primary_key=True)
    product_id:Mapped[int]=mapped_column(ForeignKey('products.id',ondelete='CASCADE'),index=True)
    material_id:Mapped[int]=mapped_column(ForeignKey('raw_materials.id'),index=True)
    quantity_per_batch:Mapped[float]=mapped_column(Float,nullable=False)
    substitute:Mapped[str|None]=mapped_column(String(180))
    notes:Mapped[str|None]=mapped_column(Text)

class Production(Base):
    __tablename__='productions'
    id:Mapped[int]=mapped_column(primary_key=True)
    product_id:Mapped[int]=mapped_column(ForeignKey('products.id'))
    batch_code:Mapped[str]=mapped_column(String(40),index=True)
    quantity:Mapped[int]=mapped_column(Integer,nullable=False)
    produced_at:Mapped[datetime]=mapped_column(DateTime,default=local_now,index=True)
    shift:Mapped[str|None]=mapped_column(String(40))
    operator:Mapped[str|None]=mapped_column(String(120))
    brand_lot:Mapped[str|None]=mapped_column(String(120))
    sand_kg:Mapped[float]=mapped_column(Float,default=0)
    cement_kg:Mapped[float]=mapped_column(Float,default=0)
    additive_kg:Mapped[float]=mapped_column(Float,default=0)
    loss_kg:Mapped[float]=mapped_column(Float,default=0)
    safety_margin_kg:Mapped[float]=mapped_column(Float,default=0)
    actual_weight_kg:Mapped[float|None]=mapped_column(Float)
    additive_r_kg:Mapped[float]=mapped_column(Float,default=0)
    additive_c_kg:Mapped[float]=mapped_column(Float,default=0)
    cement_brand:Mapped[str|None]=mapped_column(String(120))
    production_hour:Mapped[str|None]=mapped_column(String(20))
    raw_lot:Mapped[str|None]=mapped_column(String(120))
    cellulose_kg:Mapped[float]=mapped_column(Float,default=0)
    resin_kg:Mapped[float]=mapped_column(Float,default=0)
    hydrated_lime_kg:Mapped[float]=mapped_column(Float,default=0)
    filler_kg:Mapped[float]=mapped_column(Float,default=0)
    pigment_kg:Mapped[float]=mapped_column(Float,default=0)
    status:Mapped[str]=mapped_column(String(30),default='concluida')
    observation:Mapped[str|None]=mapped_column(Text)
    created_by:Mapped[str|None]=mapped_column(String(80))
    canceled_reason:Mapped[str|None]=mapped_column(Text)

class ProductionConsumption(Base):
    __tablename__='production_consumptions'
    id:Mapped[int]=mapped_column(primary_key=True)
    production_id:Mapped[int]=mapped_column(ForeignKey('productions.id',ondelete='CASCADE'),index=True)
    material_id:Mapped[int]=mapped_column(ForeignKey('raw_materials.id'))
    quantity:Mapped[float]=mapped_column(Float,nullable=False)

class StockEntry(Base):
    __tablename__='stock_entries'
    id:Mapped[int]=mapped_column(primary_key=True)
    material_id:Mapped[int]=mapped_column(ForeignKey('raw_materials.id'))
    quantity:Mapped[float]=mapped_column(Float,nullable=False)
    supplier_id:Mapped[int|None]=mapped_column(ForeignKey('suppliers.id'))
    invoice_number:Mapped[str|None]=mapped_column(String(80))
    lot:Mapped[str|None]=mapped_column(String(100))
    expires_at:Mapped[datetime|None]=mapped_column(DateTime)
    received_at:Mapped[datetime]=mapped_column(DateTime,default=local_now)
    created_by:Mapped[str|None]=mapped_column(String(80))
    notes:Mapped[str|None]=mapped_column(Text)

class StockAdjustment(Base):
    __tablename__='stock_adjustments'
    id:Mapped[int]=mapped_column(primary_key=True)
    material_id:Mapped[int|None]=mapped_column(ForeignKey('raw_materials.id'))
    product_id:Mapped[int|None]=mapped_column(ForeignKey('products.id'))
    quantity:Mapped[float]=mapped_column(Float,nullable=False)
    reason:Mapped[str]=mapped_column(String(40))
    notes:Mapped[str]=mapped_column(Text,nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=local_now)
    created_by:Mapped[str|None]=mapped_column(String(80))

class Vehicle(Base):
    __tablename__='vehicles'
    id:Mapped[int]=mapped_column(primary_key=True)
    plate:Mapped[str]=mapped_column(String(12),unique=True,nullable=False)
    description:Mapped[str|None]=mapped_column(String(120))
    driver:Mapped[str|None]=mapped_column(String(120))
    active:Mapped[bool]=mapped_column(Boolean,default=True)

class Dispatch(Base):
    __tablename__='dispatches'
    id:Mapped[int]=mapped_column(primary_key=True)
    number:Mapped[str]=mapped_column(String(40),unique=True)
    customer:Mapped[str]=mapped_column(String(160),nullable=False)
    vehicle_id:Mapped[int|None]=mapped_column(ForeignKey('vehicles.id'))
    driver:Mapped[str|None]=mapped_column(String(120))
    status:Mapped[str]=mapped_column(String(30),default='solicitada')
    requested_at:Mapped[datetime]=mapped_column(DateTime,default=local_now)
    checked_by:Mapped[str|None]=mapped_column(String(120))
    created_by:Mapped[str|None]=mapped_column(String(80))
    notes:Mapped[str|None]=mapped_column(Text)
    stock_deducted:Mapped[bool]=mapped_column(Boolean,default=False)

class DispatchItem(Base):
    __tablename__='dispatch_items'
    id:Mapped[int]=mapped_column(primary_key=True)
    dispatch_id:Mapped[int]=mapped_column(ForeignKey('dispatches.id',ondelete='CASCADE'),index=True)
    product_id:Mapped[int]=mapped_column(ForeignKey('products.id'))
    quantity:Mapped[int]=mapped_column(Integer,nullable=False)

class AuditLog(Base):
    __tablename__='audit_logs'
    id:Mapped[int]=mapped_column(primary_key=True)
    entity:Mapped[str]=mapped_column(String(60))
    entity_id:Mapped[int|None]=mapped_column(Integer)
    action:Mapped[str]=mapped_column(String(60))
    reason:Mapped[str|None]=mapped_column(Text)
    username:Mapped[str|None]=mapped_column(String(80))
    created_at:Mapped[datetime]=mapped_column(DateTime,default=local_now)
