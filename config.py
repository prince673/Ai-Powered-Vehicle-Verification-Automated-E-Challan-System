from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    # OpenAI
    OPENAI_API_KEY: str = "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"
    
    # Email
    SMTP_SERVER: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_EMAIL: str = ""
    SMTP_PASSWORD: str = ""
    
    # Twilio
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = True
    
    # Security
    SECRET_KEY: str = "your-secret-key-change-in-production-2024"
    
    # Database
    DATABASE_URL: str = "sqlite:///./vehicle_system.db"
    
    # Paths
    UPLOAD_DIR: str = "./uploads"
    CHALLAN_DIR: str = "./challans"
    DATA_DIR: str = "./data"
    
    class Config:
        env_file = ".env"
        case_sensitive = True

@lru_cache()
def get_settings():
    return Settings()

settings = get_settings()