# Smart Cloud Hub

Bulutli infratuzilmani boshqarish va xizmatlarning to'liq zanjiri: ko'p bulutli (AWS / Azure / GCP)
resurslarni hisobga olish, oylik xarajatni hisoblash va tejash bo'yicha tavsiyalar, fayllarni S3 da
saqlash, Prometheus + Grafana orqali monitoring.

Muallif: Urinbayeva Maftuna, 030-23-guruh. «Bulutli texnologiyalar» fani, mustaqil ish (MI1 + MI2).

## Arxitektura

```
Foydalanuvchi -> REST API (FastAPI, Docker, EC2) -> PostgreSQL (RDS)
                        |                         -> S3 (fayllar)
                        +-> /metrics -> Prometheus -> Grafana, Alertmanager
                        +-> CloudWatch (EC2 CPU alarm)
```

## Lokal ishga tushirish

```bash
# 1-variant: faqat Python (SQLite + lokal papka)
pip install -r requirements.txt
uvicorn app.main:app --reload
# http://localhost:8000/docs — Swagger UI

# 2-variant: to'liq zanjir (PostgreSQL + MinIO(S3) + Prometheus + Grafana)
docker compose up -d --build
# API: http://localhost:8000/docs   Prometheus: :9090   Grafana: :3000 (admin/admin)   MinIO: :9001
```

## AWS ga joylash (Terraform)

```bash
cd deploy/terraform
terraform init
terraform apply -var="db_password=..." -var="api_key=..." -var="my_ip_cidr=1.2.3.4/32" \
                -var="repo_url=https://github.com/<login>/smart-cloud-hub.git"
# Natija: api_url, bucket, db_endpoint
terraform destroy   # ishni tugatgach, xarajat bo'lmasligi uchun
```

## API

| Metod | Yo'l | Vazifasi |
|---|---|---|
| GET | /health | Xizmat, DB va S3 holati |
| GET | /metrics | Prometheus metrikalari |
| POST/GET | /projects | Loyiha yaratish / ro'yxat |
| POST/GET | /projects/{id}/resources | Bulut resursini qo'shish / ro'yxat |
| PATCH | /resources/{id}/status | running / stopped |
| GET | /projects/{id}/costs | Xarajat hisoboti va tavsiyalar |
| POST/GET | /projects/{id}/files | Faylni S3 ga yuklash / ro'yxat |
| GET | /files/{id}/download | Faylni yuklab olish |

Yozish amallari `X-API-Key` sarlavhasini talab qiladi.

## Testlar

```bash
pip install pytest httpx "moto[s3]"
pytest -q
```
