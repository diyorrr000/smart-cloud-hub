"""Smart Cloud Hub — bulutli infrastrukturani boshqarish REST API.

Xizmatlar zanjiri: API (EC2/konteyner) -> PostgreSQL (RDS) -> S3 (fayllar)
                   -> Prometheus /metrics -> Grafana (monitoring).
"""
import os
import time
from collections import defaultdict
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Header, HTTPException, Response, UploadFile
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import models, schemas
from .config import settings
from .database import Base, engine, get_db
from .metrics import BUDGET_USED, MONTHLY_COST, RESOURCES, UPLOADED_BYTES, MetricsMiddleware
from .pricing import HOURS_PER_MONTH, cheapest_alternative, hourly_price
from .storage import Storage

storage = Storage()
START_TIME = time.time()
MAX_UPLOAD = 20 * 1024 * 1024  # 20 MB


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    storage.ensure_bucket()
    yield


app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan, docs_url=None,
              description="Ko'p bulutli (AWS/Azure/GCP) resurslarni hisobga olish, xarajatni "
                          "nazorat qilish, fayllarni bulutda saqlash va monitoring.")
app.add_middleware(MetricsMiddleware)
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/docs", include_in_schema=False)
def docs():
    # Swagger UI fayllari serverning o'zidan beriladi (tashqi CDN ga bog'liq emas)
    # Fayllar lokal bo'lsa — serverdan, bo'lmasa — CDN dan
    if os.path.exists(os.path.join(STATIC_DIR, "swagger", "swagger-ui-bundle.js")):
        return get_swagger_ui_html(openapi_url="/openapi.json", title=f"{settings.app_name} — API",
                                   swagger_js_url="/static/swagger/swagger-ui-bundle.js",
                                   swagger_css_url="/static/swagger/swagger-ui.css")
    return get_swagger_ui_html(openapi_url="/openapi.json", title=f"{settings.app_name} — API")


def require_key(x_api_key: str = Header(default="")):
    if x_api_key != settings.api_key:
        raise HTTPException(401, "Noto'g'ri yoki yo'q X-API-Key")


def to_out(r: models.Resource) -> schemas.ResourceOut:
    monthly = r.hourly_cost * HOURS_PER_MONTH if r.status == "running" or r.kind == "storage" else 0.0
    return schemas.ResourceOut.model_validate(
        {**{c: getattr(r, c) for c in schemas.ResourceOut.model_fields if c != "monthly_cost"},
         "monthly_cost": round(monthly, 2)})


def get_project(db: Session, project_id: int) -> models.Project:
    p = db.get(models.Project, project_id)
    if not p:
        raise HTTPException(404, "Loyiha topilmadi")
    return p


# ---------- Xizmat holati va monitoring ----------
@app.get("/health", tags=["monitoring"])
def health(db: Session = Depends(get_db)):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    st_ok = storage.healthy()
    status = "ok" if db_ok and st_ok else "degraded"
    return {"status": status, "database": db_ok, "storage": st_ok,
            "storage_backend": storage.backend, "version": settings.version}


@app.get("/metrics", tags=["monitoring"])
def metrics(db: Session = Depends(get_db)):
    RESOURCES.clear()
    rows = db.execute(select(models.Resource.provider, models.Resource.kind, models.Resource.status,
                             func.count()).group_by(models.Resource.provider, models.Resource.kind,
                                                    models.Resource.status)).all()
    for provider, kind, status, n in rows:
        RESOURCES.labels(provider, kind, status).set(n)
    for p in db.scalars(select(models.Project)).all():
        cost = sum(to_out(r).monthly_cost for r in p.resources)
        MONTHLY_COST.labels(p.name).set(cost)
        BUDGET_USED.labels(p.name).set(cost / p.monthly_budget if p.monthly_budget else 0)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/stats", tags=["monitoring"])
def stats():
    """Veb-panel uchun metrikalar xulosasi (JSON)."""
    by_path, by_status, buckets = defaultdict(float), defaultdict(float), defaultdict(float)
    lat_sum = lat_count = uploaded = 0.0
    for fam in REGISTRY.collect():
        for s in fam.samples:
            if s.name == "hub_http_requests_total":
                by_path[f'{s.labels["method"]} {s.labels["path"]}'] += s.value
                by_status[s.labels["status"]] += s.value
            elif s.name == "hub_http_request_duration_seconds_sum":
                lat_sum += s.value
            elif s.name == "hub_http_request_duration_seconds_count":
                lat_count += s.value
            elif s.name == "hub_http_request_duration_seconds_bucket":
                buckets[s.labels["le"]] += s.value
            elif s.name == "hub_uploaded_bytes_total":
                uploaded += s.value
    total = sum(by_status.values())
    p95 = None
    if lat_count:
        for le in sorted(buckets, key=lambda x: float(x)):
            if buckets[le] >= 0.95 * lat_count:
                p95 = float(le)
                break
    return {"uptime_seconds": round(time.time() - START_TIME), "requests_total": int(total),
            "by_status": {k: int(v) for k, v in sorted(by_status.items())},
            "top_paths": dict(sorted(((k, int(v)) for k, v in by_path.items()), key=lambda x: -x[1])[:8]),
            "avg_latency_ms": round(1000 * lat_sum / lat_count, 2) if lat_count else 0,
            "p95_latency_ms": round(1000 * p95, 1) if p95 else 0,
            "latency_buckets": {le: int(v) for le, v in sorted(buckets.items(), key=lambda x: float(x[0]))},
            "uploaded_bytes": int(uploaded), "error_rate": round(
                sum(v for k, v in by_status.items() if k.startswith("5")) / total, 4) if total else 0}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


# ---------- Loyihalar ----------
@app.post("/projects", response_model=schemas.ProjectOut, status_code=201, tags=["projects"],
          dependencies=[Depends(require_key)])
def create_project(data: schemas.ProjectIn, db: Session = Depends(get_db)):
    if db.scalar(select(models.Project).where(models.Project.name == data.name)):
        raise HTTPException(409, "Bunday nomli loyiha mavjud")
    p = models.Project(**data.model_dump())
    db.add(p)
    db.commit()
    return p


@app.get("/projects", response_model=list[schemas.ProjectOut], tags=["projects"])
def list_projects(db: Session = Depends(get_db)):
    return db.scalars(select(models.Project).order_by(models.Project.id)).all()


@app.delete("/projects/{project_id}", status_code=204, tags=["projects"],
            dependencies=[Depends(require_key)])
def delete_project(project_id: int, db: Session = Depends(get_db)):
    p = get_project(db, project_id)
    for f in db.scalars(select(models.StoredFile).where(models.StoredFile.project_id == project_id)):
        storage.delete(f.key)
        db.delete(f)
    db.delete(p)
    db.commit()


# ---------- Bulut resurslari ----------
@app.post("/projects/{project_id}/resources", response_model=schemas.ResourceOut, status_code=201,
          tags=["resources"], dependencies=[Depends(require_key)])
def add_resource(project_id: int, data: schemas.ResourceIn, db: Session = Depends(get_db)):
    get_project(db, project_id)
    cost = data.hourly_cost if data.hourly_cost is not None else hourly_price(data.provider, data.kind, data.size)
    r = models.Resource(project_id=project_id, hourly_cost=cost,
                        **data.model_dump(exclude={"hourly_cost"}))
    db.add(r)
    db.commit()
    return to_out(r)


@app.get("/projects/{project_id}/resources", response_model=list[schemas.ResourceOut], tags=["resources"])
def list_resources(project_id: int, provider: str | None = None, db: Session = Depends(get_db)):
    p = get_project(db, project_id)
    return [to_out(r) for r in p.resources if provider is None or r.provider == provider]


@app.patch("/resources/{resource_id}/status", response_model=schemas.ResourceOut, tags=["resources"],
           dependencies=[Depends(require_key)])
def set_status(resource_id: int, data: schemas.StatusIn, db: Session = Depends(get_db)):
    r = db.get(models.Resource, resource_id)
    if not r:
        raise HTTPException(404, "Resurs topilmadi")
    r.status = data.status
    db.commit()
    return to_out(r)


@app.delete("/resources/{resource_id}", status_code=204, tags=["resources"],
            dependencies=[Depends(require_key)])
def delete_resource(resource_id: int, db: Session = Depends(get_db)):
    r = db.get(models.Resource, resource_id)
    if not r:
        raise HTTPException(404, "Resurs topilmadi")
    db.delete(r)
    db.commit()


# ---------- Xarajat tahlili ----------
@app.get("/projects/{project_id}/costs", response_model=schemas.CostReport, tags=["costs"])
def cost_report(project_id: int, db: Session = Depends(get_db)):
    p = get_project(db, project_id)
    by_provider, by_kind = defaultdict(float), defaultdict(float)
    tips: list[str] = []
    for r in p.resources:
        m = to_out(r).monthly_cost
        by_provider[r.provider] += m
        by_kind[r.kind] += m
        alt = cheapest_alternative(r.kind, r.size, r.provider)
        if alt and r.status == "running":
            tips.append(f"'{r.name}' ({r.provider}:{r.size}) o'rniga {alt[0]} arzonroq bo'lishi mumkin")
        if r.kind == "vm" and r.status == "stopped":
            tips.append(f"'{r.name}' to'xtatilgan — kerak bo'lmasa o'chirib, disk xarajatini tejang")
    total = round(sum(by_provider.values()), 2)
    used = round(100 * total / p.monthly_budget, 1) if p.monthly_budget else 0.0
    if used > 100:
        tips.insert(0, "Byudjet oshib ketdi: Reserved/Savings Plan yoki Spot instansiyalarni ko'rib chiqing")
    return schemas.CostReport(project_id=p.id, project=p.name, monthly_budget=p.monthly_budget,
                              estimated_monthly_cost=total, budget_used_percent=used,
                              over_budget=used > 100,
                              by_provider={k: round(v, 2) for k, v in by_provider.items()},
                              by_kind={k: round(v, 2) for k, v in by_kind.items()},
                              recommendations=tips)


# ---------- Fayllar (bulutli obyektli saqlash) ----------
@app.post("/projects/{project_id}/files", response_model=schemas.FileOut, status_code=201,
          tags=["files"], dependencies=[Depends(require_key)])
async def upload_file(project_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    get_project(db, project_id)
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Fayl hajmi 20 MB dan oshmasligi kerak")
    ctype = file.content_type or "application/octet-stream"
    key = storage.put(project_id, file.filename or "file", data, ctype)
    UPLOADED_BYTES.labels(storage.backend).inc(len(data))
    rec = models.StoredFile(project_id=project_id, key=key, filename=file.filename or "file",
                            size_bytes=len(data), content_type=ctype, backend=storage.backend)
    db.add(rec)
    db.commit()
    return rec


@app.get("/projects/{project_id}/files", response_model=list[schemas.FileOut], tags=["files"])
def list_files(project_id: int, db: Session = Depends(get_db)):
    get_project(db, project_id)
    return db.scalars(select(models.StoredFile).where(models.StoredFile.project_id == project_id)).all()


@app.get("/files/{file_id}/download", tags=["files"])
def download_file(file_id: int, db: Session = Depends(get_db)):
    f = db.get(models.StoredFile, file_id)
    if not f:
        raise HTTPException(404, "Fayl topilmadi")
    return Response(storage.get(f.key), media_type=f.content_type,
                    headers={"Content-Disposition": f'attachment; filename="{f.filename}"'})
