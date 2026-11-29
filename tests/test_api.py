"""Integratsion testlar: API + SQLite + S3 (moto orqali emulyatsiya)."""
import os

os.environ["DATABASE_URL"] = "sqlite:///./test_hub.db"
os.environ["S3_BUCKET"] = "smart-cloud-hub-test"
os.environ["AWS_ACCESS_KEY_ID"] = "test"
os.environ["AWS_SECRET_ACCESS_KEY"] = "test"
os.environ["API_KEY"] = "secret"

import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

H = {"X-API-Key": "secret"}


@pytest.fixture(scope="module")
def client():
    if os.path.exists("test_hub.db"):
        os.remove("test_hub.db")
    with mock_aws():
        from app.main import app
        with TestClient(app) as c:
            yield c
    os.remove("test_hub.db")


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": True, "storage": True,
                        "storage_backend": "s3", "version": "1.0.0"}


def test_auth_required(client):
    assert client.post("/projects", json={"name": "x1", "owner": "a"}).status_code == 401


def test_full_chain(client):
    p = client.post("/projects", json={"name": "smart-hub-demo", "owner": "Urinbayeva M.",
                                       "monthly_budget": 30}, headers=H)
    assert p.status_code == 201
    pid = p.json()["id"]
    assert client.post("/projects", json={"name": "smart-hub-demo", "owner": "x"}, headers=H).status_code == 409

    vm = client.post(f"/projects/{pid}/resources", headers=H, json={
        "name": "api-server", "kind": "vm", "provider": "aws", "size": "t3.micro"}).json()
    assert vm["hourly_cost"] == 0.0104 and vm["monthly_cost"] == 7.59
    db = client.post(f"/projects/{pid}/resources", headers=H, json={
        "name": "main-db", "kind": "database", "provider": "aws", "size": "db.t4g.micro"}).json()
    assert db["monthly_cost"] == 12.41
    st = client.post(f"/projects/{pid}/resources", headers=H, json={
        "name": "datasets", "kind": "storage", "provider": "aws", "size": "500GB"}).json()
    assert st["monthly_cost"] == 11.5

    cost = client.get(f"/projects/{pid}/costs").json()
    assert cost["estimated_monthly_cost"] == pytest.approx(31.5, abs=0.01)
    assert cost["over_budget"] is True
    assert any("azure" in t for t in cost["recommendations"])  # storage: Azure Blob arzonroq

    stopped = client.patch(f"/resources/{vm['id']}/status", json={"status": "stopped"}, headers=H).json()
    assert stopped["monthly_cost"] == 0
    assert client.get(f"/projects/{pid}/costs").json()["over_budget"] is False

    up = client.post(f"/projects/{pid}/files", headers=H,
                     files={"file": ("dataset.csv", b"id,value\n1,42\n", "text/csv")})
    assert up.status_code == 201 and up.json()["backend"] == "s3"
    fid = up.json()["id"]
    dl = client.get(f"/files/{fid}/download")
    assert dl.content == b"id,value\n1,42\n"
    assert len(client.get(f"/projects/{pid}/files").json()) == 1

    m = client.get("/metrics").text
    assert 'hub_project_monthly_cost_usd{project="smart-hub-demo"}' in m
    assert "hub_http_requests_total" in m
    assert 'hub_resources{kind="vm",provider="aws",status="stopped"} 1.0' in m

    assert client.delete(f"/projects/{pid}", headers=H).status_code == 204
    assert client.get(f"/projects/{pid}/costs").status_code == 404
