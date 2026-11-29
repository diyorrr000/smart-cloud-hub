"""Serverga joylangandan keyin demo ma'lumotlarni bir marta kiritish (takroran ishlatilsa — o'tkazib yuboradi)."""
import os
import random

import httpx

c = httpx.Client(base_url=os.getenv("BASE", "http://localhost:8000"), timeout=15)
H = {"X-API-Key": os.getenv("API_KEY", "dev-key")}

if c.get("/projects").json():
    print("Ma'lumotlar allaqachon bor")
    raise SystemExit

PROJECTS = [
    ("smart-hub-core", "Urinbayeva M.", 40, [
        ("api-gateway", "vm", "azure", "eastus", "B1s"),
        ("worker-node", "vm", "aws", "us-east-1", "t3.small"),
        ("hub-postgres", "database", "azure", "eastus", "pg-B1ms"),
        ("hub-files", "storage", "azure", "eastus", "200GB"),
    ]),
    ("tatu-elearning", "030-23 guruh", 60, [
        ("lms-web", "vm", "azure", "eastus", "B1ms"),
        ("lms-db", "database", "aws", "us-east-1", "db.t4g.micro"),
        ("video-archive", "storage", "aws", "us-east-1", "1000GB"),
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

res = c.get(f"/projects/{ids['tatu-elearning']}/resources").json()
c.patch(f"/resources/{[r for r in res if r['name'] == 'test-runner'][0]['id']}/status", headers=H, json={"status": "stopped"})

pid = ids["smart-hub-core"]
csv = "sana,provayder,xarajat_usd\n" + "\n".join(
    f"2026-11-{d:02d},{random.choice(['aws', 'azure', 'gcp'])},{random.uniform(0.5, 3):.2f}" for d in range(1, 29))
c.post(f"/projects/{pid}/files", headers=H, files={"file": ("xarajatlar_noyabr.csv", csv.encode(), "text/csv")})
c.post(f"/projects/{pid}/files", headers=H, files={"file": ("arxitektura.json", b'{"api":"azure-vm","db":"postgres","files":"s3"}', "application/json")})
print("Demo ma'lumotlar kiritildi")
