from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os

from config import settings
from database import User, VehicleDocument, get_db
from auth import AuthService

# Import routers
from .routers import auth, vehicle, challan, admin, websocket

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    db = next(get_db())
    
    # Create admin user if not exists
    if not db.query(User).filter(User.username == "admin").first():
        admin_user = User(
            username="admin",
            email="admin@system.com",
            hashed_password=AuthService.get_password_hash("admin123"),
            role="admin",
            is_active=True
        )
        db.add(admin_user)
        db.commit()
        print("Admin user created: username='admin', password='admin123'")

    # Add sample vehicle data if the table is empty
    if db.query(VehicleDocument).count() == 0:
        sample_vehicles = [
            VehicleDocument(plate_number="MH12AB1234", owner_name="Rahul Sharma", phone="9876543210", email="rahul@example.com", insurance_expiry="2023-12-31", puc_expiry="2024-01-15", rc_status="Active", license_expiry="2025-06-30"),
            VehicleDocument(plate_number="DL01CD5678", owner_name="Priya Singh", phone="9123456789", email="priya@example.com", insurance_expiry="2024-08-15", puc_expiry="2023-11-20", rc_status="Active", license_expiry="2024-03-10"),
            VehicleDocument(plate_number="KA05EF9012", owner_name="Amit Kumar", phone="9988776655", email="amit@example.com", insurance_expiry="2024-12-31", puc_expiry="2024-09-30", rc_status="Active", license_expiry="2026-01-01"),
            VehicleDocument(plate_number="TN09XY4567", owner_name="Lakshmi Iyer", phone="9445556666", email="lakshmi@example.com", insurance_expiry="2023-06-30", puc_expiry="2023-12-31", rc_status="Active", license_expiry="2023-09-15")
        ]
        db.add_all(sample_vehicles)
        db.commit()
        print("Sample vehicle data added.")
    
    db.close()
    
    print("\n" + "="*60)
    print(f" System ready!")
    print(f"API Server: http://localhost:{settings.PORT}")
    print(f"API Docs: http://localhost:{settings.PORT}/docs")
    print("="*60 + "\n")
    
    yield
    
    # Shutdown
    print("API shutting down.")

app = FastAPI(
    title="Vehicle Verification System",
    version="2.0.0",
    description="AI-Powered ALPR System with E-Challan Generation",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create necessary directories
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(settings.CHALLAN_DIR, exist_ok=True)
os.makedirs(settings.DATA_DIR, exist_ok=True)

# Include routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(vehicle.router, prefix="/api", tags=["Vehicle Scanning"])
app.include_router(challan.router, prefix="/api", tags=["Challans"])
app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])
app.include_router(websocket.router, tags=["WebSockets"])

@app.get("/")
def root():
    return {
        "message": "🚗 Vehicle Verification System API v2.0",
        "status": "operational",
        "docs": "/docs"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=True,
        log_level="info"
    )
