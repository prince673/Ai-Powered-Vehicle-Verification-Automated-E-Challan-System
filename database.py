from sqlalchemy import create_engine, Column, Integer, String, DateTime, Float, Boolean, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
from config import settings

# Database setup
DATABASE_URL = settings.DATABASE_URL

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {},
    echo=settings.DEBUG
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ===== USER MODEL =====
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(20), default="police")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

# ===== VEHICLE DOCUMENTS MODEL =====
class VehicleDocument(Base):
    __tablename__ = "vehicle_documents"
    
    id = Column(Integer, primary_key=True, index=True)
    plate_number = Column(String(20), unique=True, index=True, nullable=False)
    owner_name = Column(String(100), nullable=False)
    phone = Column(String(15), nullable=False)
    email = Column(String(100), nullable=False)
    insurance_expiry = Column(String(10), nullable=False)
    puc_expiry = Column(String(10), nullable=False)
    rc_status = Column(String(20), default="Active")
    license_expiry = Column(String(10), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

# ===== SCANNED VEHICLES MODEL =====
class ScannedVehicle(Base):
    __tablename__ = "scanned_vehicles"
    
    id = Column(Integer, primary_key=True, index=True)
    plate_number = Column(String(20), index=True, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    location = Column(String(100))
    image_path = Column(String(255), nullable=False)
    status = Column(String(20), default="pending")
    challan_id = Column(String(50))
    scanned_by = Column(Integer)
    risk_score = Column(Integer, default=0)
    confidence = Column(Float, default=0.0)

# ===== CHALLAN MODEL =====
class Challan(Base):
    __tablename__ = "challans"
    
    id = Column(Integer, primary_key=True, index=True)
    challan_id = Column(String(50), unique=True, index=True, nullable=False)
    plate_number = Column(String(20), nullable=False)
    owner_name = Column(String(100), nullable=False)
    owner_phone = Column(String(15), nullable=False)
    owner_email = Column(String(100), nullable=False)
    violations = Column(Text, nullable=False)
    total_penalty = Column(Float, nullable=False)
    payment_status = Column(String(20), default="unpaid")
    created_at = Column(DateTime, default=datetime.utcnow)
    issued_by = Column(Integer)
    pdf_path = Column(String(255))

# ===== AUDIT LOG MODEL =====
class AuditLog(Base):
    __tablename__ = "audit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    action = Column(String(50), nullable=False)
    user_id = Column(Integer)
    target_plate = Column(String(20))
    reason = Column(Text)
    extra_data = Column(Text)  # ✅ CHANGED from 'metadata' to 'extra_data'
    ip_address = Column(String(45))
    timestamp = Column(DateTime, default=datetime.utcnow)

# ===== DATABASE FUNCTIONS =====
def init_db():
    """Initialize database tables"""
    Base.metadata.create_all(bind=engine)

def get_db():
    """Database dependency"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()