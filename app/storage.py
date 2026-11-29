"""Obyektli saqlash qatlami: AWS S3 (yoki S3-mos MinIO), zaxira sifatida lokal disk."""
import os
import uuid

import boto3

from .config import settings


class Storage:
    def __init__(self):
        self.backend = "s3" if settings.s3_bucket else "local"
        if self.backend == "s3":
            self.client = boto3.client("s3", region_name=settings.aws_region,
                                       endpoint_url=settings.s3_endpoint_url)
            self.bucket = settings.s3_bucket
        else:
            os.makedirs(settings.local_storage_dir, exist_ok=True)

    def ensure_bucket(self):
        if self.backend != "s3":
            return
        existing = [b["Name"] for b in self.client.list_buckets().get("Buckets", [])]
        if self.bucket not in existing:
            kwargs = {"Bucket": self.bucket}
            if settings.aws_region != "us-east-1":
                kwargs["CreateBucketConfiguration"] = {"LocationConstraint": settings.aws_region}
            self.client.create_bucket(**kwargs)

    def put(self, project_id: int, filename: str, data: bytes, content_type: str) -> str:
        key = f"projects/{project_id}/{uuid.uuid4().hex}-{os.path.basename(filename)}"
        if self.backend == "s3":
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        else:
            path = os.path.join(settings.local_storage_dir, key)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        return key

    def get(self, key: str) -> bytes:
        if self.backend == "s3":
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        with open(os.path.join(settings.local_storage_dir, key), "rb") as f:
            return f.read()

    def delete(self, key: str) -> None:
        if self.backend == "s3":
            self.client.delete_object(Bucket=self.bucket, Key=key)
        else:
            path = os.path.join(settings.local_storage_dir, key)
            if os.path.exists(path):
                os.remove(path)

    def healthy(self) -> bool:
        try:
            if self.backend == "s3":
                self.client.head_bucket(Bucket=self.bucket)
            return True
        except Exception:
            return False
