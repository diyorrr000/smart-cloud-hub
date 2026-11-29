"""Demo ma'lumotlar va sinov yuklamasi (load test). Ishlatish: python scripts/seed_demo.py"""
import random
import time

import httpx

BASE = "http://localhost:8000"
H = {"X-API-Key": "dev-key"}
c = httpx.Client(base_url=BASE, timeout=10)

PROJECTS = [
    ("smart-hub-core", "Urinbayeva M.", 40, [
        ("api-gateway", "vm", "aws", "us-east-1", "t3.micro"),
        ("worker-node", "vm", "aws", "us-east-1", "t3.small"),
        ("hub-postgres", "database", "aws", "us-east-1", "db.t4g.micro"),
        ("hub-files", "storage", "aws", "us-east-1", "200GB"),
    ]),
    ("tatu-elearning", "030-23 guruh", 60, [
        ("lms-web", "vm", "azure", "eastus", "B1ms"),
        ("lms-db", "database", "azure", "eastus", "pg-B1ms"),
        ("video-archive", "storage", "azure", "eastus", "1000GB"),
        ("test-runner", "vm", "gcp", "us-central1", "e2-small"),
    ]),
    ("iot-analytics", "Urinbayeva M.", 25, [
        ("ingest-vm", "vm", "gcp", "us-central1", "e2-micro"),
        ("timeseries-db", "database", "gcp", "us-central1", "db-f1-micro"),
        ("raw-data", "storage", "gcp", "us-central1", "150GB"),
    ]),
]

ids = {}
for name, owner, budget, res in PROJECTS:
    p = c.post("/projects", headers=H, json={"name": name, "owner": owner, "monthly_budget": budget}).json()
    ids[name] = p["id"]
    for rn, kind, prov, reg, size in res:
        c.post(f"/projects/{p['id']}/resources", headers=H,
               json={"name": rn, "kind": kind, "provider": prov, "region": reg, "size": size})

# Bitta VM ni to'xtatamiz (xarajat kamayishini ko'rsatish uchun)
res = c.get(f"/projects/{ids['tatu-elearning']}/resources").json()
c.patch(f"/resources/{[r for r in res if r['name'] == 'test-runner'][0]['id']}/status",
        headers=H, json={"status": "stopped"})

# Fayllarni S3 ga yuklash
pid = ids["smart-hub-core"]
csv = "sana,provayder,xarajat_usd\n" + "\n".join(
    f"2026-11-{d:02d},{random.choice(['aws','azure','gcp'])},{random.uniform(0.5, 3):.2f}" for d in range(1, 29))
c.post(f"/projects/{pid}/files", headers=H, files={"file": ("xarajatlar_noyabr.csv", csv.encode(), "text/csv")})
c.post(f"/projects/{pid}/files", headers=H, files={"file": ("arxitektura.json", b'{"api":"ec2","db":"rds","files":"s3"}' * 40, "application/json")})
c.post(f"/projects/{pid}/files", headers=H, files={"file": ("server_backup.tar.gz", random.randbytes(2_400_000), "application/gzip")})
c.post(f"/projects/{pid}/files", headers=H, files={"file": ("hisobot_MI2.pdf", random.randbytes(850_000), "application/pdf")})

# Sinov yuklamasi: ~600 so'rov, shu jumladan ataylab xato so'rovlar
paths = ["/projects", "/health", f"/projects/{pid}/resources", f"/projects/{pid}/costs", f"/projects/{pid}/files"]
t0 = time.time()
for i in range(600):
    c.get(random.choice(paths))
    if i % 40 == 0:
        c.get("/projects/999/costs")                      # 404
        c.post("/projects", json={"name": "x", "owner": "y"})  # 401 (kalitsiz)
    if i % 100 == 0:
        c.post(f"/projects/{pid}/resources", headers=H, json={"name": "bad", "kind": "tpu"})  # 422
print(f"Yuklama tugadi: {time.time() - t0:.1f} s")
print(c.get("/stats").json())
