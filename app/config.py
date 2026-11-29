"""Smart Cloud Hub — sozlamalar (12-factor: hammasi muhit o'zgaruvchilaridan)."""
import os


class Settings:
    app_name: str = "Smart Cloud Hub"
    version: str = "1.0.0"
    # Lokal: SQLite; bulutda: postgresql+psycopg://user:pass@<rds-endpoint>:5432/hub
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./hub.db")
    # S3 (AWS) yoki S3-mos (MinIO). Bo'sh bo'lsa — lokal papka ishlatiladi.
    s3_bucket: str = os.getenv("S3_BUCKET", "")
    s3_endpoint_url: str | None = os.getenv("S3_ENDPOINT_URL") or None
    aws_region: str = os.getenv("AWS_REGION", "us-east-1")
    local_storage_dir: str = os.getenv("LOCAL_STORAGE_DIR", "./storage")
    api_key: str = os.getenv("API_KEY", "dev-key")


settings = Settings()
