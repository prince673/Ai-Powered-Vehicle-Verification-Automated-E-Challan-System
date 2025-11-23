from contextlib import asynccontextmanager
from fastapi import FastAPI, File, UploadFile, HTTPException, Depends, Form, WebSocket, WebSocketDisconnect, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import shutil
import os
from datetime import datetime
import json
import cv2
import numpy as np
import base64

from config import settings
from database import (
    get_db, User, VehicleDocument, ScannedVehicle, 
    Challan, AuditLog, init_db
)
from auth import AuthService, get_current_user, require_role
from alpr.ocr_reader import OCRReader
from services.ai_service import AIService
from services.challan_service import ChallanService
from utils.signed_urls import url_generator

# ===== PYDANTIC MODELS =====

class UserCreate(BaseModel):
    username: str
    email: str
    password: str
    role: str = "police"

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    is_active: bool

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse

class ManualOverride(BaseModel):
    plate_number: str
    override_status: str
    reason: str

# ===== STARTUP EVENT =====
@asynccontextmanager
async def startup_event():
    db = next(get_db())
    
    # Create admin user if not exists
    admin = db.query(User).filter(User.username == "admin").first()
    if not admin:
        admin_user = User(
            username="admin",
            email="admin@system.com",
            hashed_password=AuthService.get_password_hash("admin123"),
            role="admin",
            is_active=True
        )
        db.add(admin_user)
        db.commit()
        print("Admin user created")
        print("Username: admin")
        print("Password: admin123")
    
    # Add sample vehicle documents if empty
    if db.query(VehicleDocument).count() == 0:
        sample_vehicles = [
            VehicleDocument(
                plate_number="MH12AB1234",
                owner_name="Rahul Sharma",
                phone="9876543210",
                email="rahul@example.com",
                insurance_expiry="2023-12-31",  # Expired
                puc_expiry="2024-01-15",
                rc_status="Active",
                license_expiry="2025-06-30"
            ),
            VehicleDocument(
                plate_number="DL01CD5678",
                owner_name="Priya Singh",
                phone="9123456789",
                email="priya@example.com",
                insurance_expiry="2024-08-15",
                puc_expiry="2023-11-20",  # Expired
                rc_status="Active",
                license_expiry="2024-03-10"  # Expired
            ),
            VehicleDocument(
                plate_number="KA05EF9012",
                owner_name="Amit Kumar",
                phone="9988776655",
                email="amit@example.com",
                insurance_expiry="2024-12-31",
                puc_expiry="2024-09-30",
                rc_status="Active",
                license_expiry="2026-01-01"
            ),
            VehicleDocument(
                plate_number="TN09XY4567",
                owner_name="Lakshmi Iyer",
                phone="9445556666",
                email="lakshmi@example.com",
                insurance_expiry="2023-06-30",  # Expired
                puc_expiry="2023-12-31",  # Expired
                rc_status="Active",
                license_expiry="2023-09-15"  # Expired - Multiple violations
            )
        ]
        db.add_all(sample_vehicles)
        db.commit()
        print("OK - Sample vehicle data added (4 vehicles)")
    
    db.close()
    
    print("\n" + "="*60)
    print(f" System ready!")
    print(f"API Server: http://localhost:{settings.PORT}")
    print(f"API Docs: http://localhost:{settings.PORT}/docs")
    print("="*60 + "\n")

    yield

    #shutdown (nothing needed for now))

# ===== INITIALIZE FASTAPI =====
app = FastAPI(
    title="Vehicle Verification System",
    version="2.0.0",
    description="AI-Powered ALPR System with E-Challan Generation",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=startup_event
)

# ===== CORS MIDDLEWARE =====
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===== CREATE DIRECTORIES =====
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(settings.CHALLAN_DIR, exist_ok=True)
os.makedirs(settings.DATA_DIR, exist_ok=True)

# ===== MOUNT STATIC FILES =====
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")
app.mount("/challans", StaticFiles(directory=settings.CHALLAN_DIR), name="challans")

# ===== INITIALIZE SERVICES =====
ocr_reader = OCRReader()
ai_service = AIService()

# ===== ROOT ENDPOINT =====
@app.get("/")
def root():
    """Root endpoint with API information"""
    return {
        "message": "🚗 Vehicle Verification System API v2.0",
        "status": "operational",
        "docs": "/docs",
        "features": [
            "ALPR - Automatic License Plate Recognition",
            "AI Document Verification (OpenAI GPT-4)",
            "E-Challan Generation & Notification",
            "User Authentication & Authorization",
            "Database Persistence (SQLite/PostgreSQL)",
            "Live Camera Feed Support",
            "Secure Signed URLs",
            "Complete Audit Trail"
        ],
        "endpoints": {
            "auth": "/api/auth/*",
            "vehicles": "/api/vehicles/*",
            "upload": "/api/upload",
            "verify": "/api/verify/{plate_number}",
            "challans": "/api/challans",
            "admin": "/api/stats",
            "websocket": "/ws/camera"
        }
    }

# ===== AUTHENTICATION ENDPOINTS =====

@app.post("/api/auth/register", response_model=UserResponse)
def register(user: UserCreate, db: Session = Depends(get_db)):
    """Register new user"""
    # Check if username already exists
    if db.query(User).filter(User.username == user.username).first():
        raise HTTPException(status_code=400, detail="Username already exists")
    
    # Check if email already exists
    if db.query(User).filter(User.email == user.email).first():
        raise HTTPException(status_code=400, detail="Email already exists")
    
    # Create new user
    new_user = User(
        username=user.username,
        email=user.email,
        hashed_password=AuthService.get_password_hash(user.password),
        role=user.role
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return new_user

@app.post("/api/auth/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Login user and return JWT token"""
    user = AuthService.authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password"
        )
    
    # Create access token
    access_token = AuthService.create_access_token(
        data={"sub": user.username, "role": user.role}
    )
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active
        }
    }

@app.get("/api/auth/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Get current logged-in user info"""
    return current_user

# ===== VEHICLE SCANNING ENDPOINTS =====

@app.post("/api/upload")
async def upload_image(
    file: UploadFile = File(...),
    location: str = Form("Unknown"),
    current_user: User = Depends(require_role(["admin", "police"])),
    db: Session = Depends(get_db)
):
    """Upload vehicle image and extract number plate (Requires authentication)"""
    
    try:
        # Save uploaded file
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{timestamp}_{file.filename}"
        filepath = os.path.join(settings.UPLOAD_DIR, filename)
        
        with open(filepath, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Extract number plate using ALPR
        plate_number = ocr_reader.process_image(filepath)
        
        if not plate_number:
            raise HTTPException(status_code=400, detail="Could not detect number plate. Please ensure the image is clear.")
        
        # Save to database
        scanned_vehicle = ScannedVehicle(
            plate_number=plate_number,
            location=location,
            image_path=filepath,
            scanned_by=current_user.id,
            status="pending"
        )
        db.add(scanned_vehicle)
        
        # Audit log
        audit = AuditLog(
            action="upload",
            user_id=current_user.id,
            target_plate=plate_number,
            extra_data=json.dumps({"location": location, "image": filename})
        )
        db.add(audit)
        
        db.commit()
        db.refresh(scanned_vehicle)
        
        return {
            "success": True,
            "scan_id": scanned_vehicle.id,
            "plate_number": plate_number,
            "image_path": f"/uploads/{filename}",
            "scanned_by": current_user.username,
            "message": "Vehicle scanned successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@app.get("/api/verify/{plate_number}")
async def verify_vehicle(
    plate_number: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Verify vehicle documents and generate report"""
    
    try:
        # Get vehicle documents from database
        vehicle_doc = db.query(VehicleDocument).filter(
            VehicleDocument.plate_number == plate_number
        ).first()
        
        if not vehicle_doc:
            raise HTTPException(
                status_code=404, 
                detail=f"Vehicle {plate_number} not found in database"
            )
        
        # Prepare document data for AI analysis
        documents = {
            'owner_name': vehicle_doc.owner_name,
            'insurance_expiry': vehicle_doc.insurance_expiry,
            'puc_expiry': vehicle_doc.puc_expiry,
            'rc_status': vehicle_doc.rc_status,
            'license_expiry': vehicle_doc.license_expiry
        }
        
        # AI Analysis
        ai_result = ai_service.analyze_documents(plate_number, documents)
        
        # Prepare response
        result = {
            "plate_number": plate_number,
            "owner": {
                "name": vehicle_doc.owner_name,
                "phone": vehicle_doc.phone,
                "email": vehicle_doc.email
            },
            "documents": {
                "insurance": {
                    "expiry": vehicle_doc.insurance_expiry,
                    "status": "valid" if ai_result['individual_penalties'].get('insurance', 0) == 0 else "expired"
                },
                "puc": {
                    "expiry": vehicle_doc.puc_expiry,
                    "status": "valid" if ai_result['individual_penalties'].get('puc', 0) == 0 else "expired"
                },
                "license": {
                    "expiry": vehicle_doc.license_expiry,
                    "status": "valid" if ai_result['individual_penalties'].get('license', 0) == 0 else "expired"
                },
                "rc": vehicle_doc.rc_status
            },
            "risk_score": ai_result['risk_score'],
            "violations": ai_result['violations'],
            "total_penalty": ai_result['total_penalty'],
            "individual_penalties": ai_result['individual_penalties'],
            "recommendations": ai_result.get('recommendations', '')
        }
        
        # Update scanned vehicle status
        scanned = db.query(ScannedVehicle).filter(
            ScannedVehicle.plate_number == plate_number
        ).order_by(ScannedVehicle.timestamp.desc()).first()
        
        if scanned:
            scanned.risk_score = ai_result['risk_score']
            scanned.status = "violation" if ai_result['total_penalty'] > 0 else "verified"
        
        # Audit log
        audit = AuditLog(
            action="verify",
            user_id=current_user.id,
            target_plate=plate_number,
            extra_data=json.dumps({
                "risk_score": ai_result['risk_score'],
                "penalty": ai_result['total_penalty']
            })
        )
        db.add(audit)
        db.commit()
        
        # If violations found, create and send challan
        if ai_result['total_penalty'] > 0:
            challan_service = ChallanService()
            challan_result = await challan_service.create_and_send_challan(
                result, db, current_user.id
            )
            result['challan'] = challan_result
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Verification failed: {str(e)}")

@app.get("/api/vehicles/scanned")
def get_scanned_vehicles(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all scanned vehicles with pagination"""
    vehicles = db.query(ScannedVehicle).order_by(
        ScannedVehicle.timestamp.desc()
    ).offset(skip).limit(limit).all()
    
    total = db.query(ScannedVehicle).count()
    
    return {
        "vehicles": vehicles,
        "total": total,
        "skip": skip,
        "limit": limit
    }

# ===== CHALLAN ENDPOINTS =====

@app.get("/api/challans")
def get_all_challans(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_role(["admin", "police"])),
    db: Session = Depends(get_db)
):
    """Get all challans (Admin/Police only)"""
    challans = db.query(Challan).order_by(
        Challan.created_at.desc()
    ).offset(skip).limit(limit).all()
    
    total = db.query(Challan).count()
    
    return {
        "challans": challans,
        "total": total
    }

@app.get("/api/challan/{challan_id}")
def get_challan_pdf(challan_id: str):
    """Download challan PDF (public access)"""
    try:
        pdf_path = os.path.join(settings.CHALLAN_DIR, f"{challan_id}.pdf")
        if not os.path.exists(pdf_path):
            raise HTTPException(status_code=404, detail="Challan not found")
        
        return FileResponse(
            pdf_path,
            media_type='application/pdf',
            filename=f"{challan_id}.pdf"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/challan/secure")
def get_challan_secure(
    challan_id: str = Query(...),
    expires: int = Query(...),
    signature: str = Query(...)
):
    """Download challan with signed URL (expires after set time)"""
    
    # Verify signature
    if not url_generator.verify_signature(challan_id, expires, signature):
        raise HTTPException(
            status_code=403,
            detail="Invalid or expired link. Please request a new download link."
        )
    
    pdf_path = os.path.join(settings.CHALLAN_DIR, f"{challan_id}.pdf")
    if not os.path.exists(pdf_path):
        raise HTTPException(status_code=404, detail="Challan not found")
    
    return FileResponse(
        pdf_path,
        media_type='application/pdf',
        filename=f"{challan_id}.pdf"
    )

# ===== MANUAL OVERRIDE ENDPOINT =====

@app.post("/api/override")
async def manual_override(
    override: ManualOverride,
    current_user: User = Depends(require_role(["admin", "police"])),
    db: Session = Depends(get_db)
):
    """Manual override for false positives (Admin/Police only)"""
    
    # Find scanned vehicle
    scanned = db.query(ScannedVehicle).filter(
        ScannedVehicle.plate_number == override.plate_number
    ).order_by(ScannedVehicle.timestamp.desc()).first()
    
    if not scanned:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    
    # Update status
    scanned.status = override.override_status
    
    # Create audit log
    audit = AuditLog(
        action="manual_override",
        user_id=current_user.id,
        target_plate=override.plate_number,
        reason=override.reason,
        extra_data=json.dumps({
            "new_status": override.override_status,
            "previous_status": scanned.status
        })
    )
    db.add(audit)
    db.commit()
    
    return {
        "success": True,
        "message": f"Override applied by {current_user.username}",
        "new_status": override.override_status
    }

# ===== ADMIN ENDPOINTS =====

@app.get("/api/stats")
def get_statistics(
    current_user: User = Depends(require_role(["admin"])),
    db: Session = Depends(get_db)
):
    """Get system statistics (Admin only)"""
    
    total_scans = db.query(ScannedVehicle).count()
    total_violations = db.query(ScannedVehicle).filter(
        ScannedVehicle.status == "violation"
    ).count()
    total_challans = db.query(Challan).count()
    
    # Calculate total penalty amount
    total_penalty_result = db.query(
        db.func.sum(Challan.total_penalty)
    ).scalar()
    total_penalty = float(total_penalty_result) if total_penalty_result else 0.0
    
    # Calculate compliance rate
    compliance_rate = round(
        (total_scans - total_violations) / total_scans * 100, 2
    ) if total_scans > 0 else 0
    
    return {
        "total_scans": total_scans,
        "total_violations": total_violations,
        "total_challans": total_challans,
        "total_penalty_amount": total_penalty,
        "compliance_rate": compliance_rate
    }

@app.get("/api/audit-logs")
def get_audit_logs(
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(require_role(["admin"])),
    db: Session = Depends(get_db)
):
    """Get audit logs (Admin only)"""
    
    logs = db.query(AuditLog).order_by(
        AuditLog.timestamp.desc()
    ).offset(skip).limit(limit).all()
    
    return {
        "logs": logs,
        "total": db.query(AuditLog).count()
    }

# ===== WEBSOCKET FOR LIVE CAMERA =====

@app.websocket("/ws/camera")
async def websocket_camera(websocket: WebSocket):
    """WebSocket endpoint for live camera feed"""
    await websocket.accept()
    
    try:
        while True:
            # Receive frame from client
            data = await websocket.receive_text()
            
            try:
                # Decode base64 image
                img_data = base64.b64decode(data.split(',')[1])
                np_arr = np.frombuffer(img_data, np.uint8)
                frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                
                # Save frame temporarily
                temp_path = f"{settings.UPLOAD_DIR}/live_{datetime.now().timestamp()}.jpg"
                cv2.imwrite(temp_path, frame)
                
                # Process with ALPR
                plate_number = ocr_reader.process_image(temp_path)
                
                if plate_number:
                    await websocket.send_json({
                        "status": "detected",
                        "plate_number": plate_number,
                        "timestamp": datetime.now().isoformat(),
                        "image_path": temp_path
                    })
                else:
                    await websocket.send_json({
                        "status": "no_plate",
                        "message": "No plate detected in frame"
                    })
                    
            except Exception as e:
                await websocket.send_json({
                    "status": "error",
                    "message": str(e)
                })
                
    except WebSocketDisconnect:
        print("📹 Camera feed disconnected")

# ===== RUN SERVER =====
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host=settings.HOST,
        port=settings.PORT,
        log_level="info"
    )