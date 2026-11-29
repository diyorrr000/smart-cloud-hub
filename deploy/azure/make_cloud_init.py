"""Azure VM uchun cloud-init (Custom data) faylini yaratadi: loyiha kodi ichiga joylanadi,
maxfiy kalitlar esa VM ichida tasodifiy generatsiya qilinadi."""
import base64, io, os, tarfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
SKIP = ("__pycache__", "cloud-init.yaml", ".pytest_cache", "static/swagger", ".db", ".git")
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w:gz", compresslevel=9) as t:
    for d in ["app", "scripts", "monitoring", "deploy/azure", "Dockerfile", "requirements.txt", "README.md"]:
        t.add(os.path.join(ROOT, d), arcname=d, filter=lambda ti: None if any(x in ti.name for x in SKIP) else ti)
b64 = base64.b64encode(buf.getvalue()).decode()

cloud_init = f"""#cloud-config
package_update: true
packages: [docker.io, docker-compose-v2]
swap:
  filename: /swapfile
  size: 2G
write_files:
  - path: /opt/hub.tar.gz
    encoding: b64
    content: {b64}
runcmd:
  - mkdir -p /opt/smart-cloud-hub && tar xzf /opt/hub.tar.gz -C /opt/smart-cloud-hub
  - systemctl enable --now docker
  - cd /opt/smart-cloud-hub/deploy/azure && printf "API_KEY=%s\\nDB_PASSWORD=%s\\nMINIO_PASSWORD=%s\\n" $(openssl rand -hex 12) $(openssl rand -hex 16) $(openssl rand -hex 16) > .env && chmod 600 .env
  - cd /opt/smart-cloud-hub/deploy/azure && docker compose -f docker-compose.azure.yml --env-file .env up -d --build
  - sleep 40
  - cd /opt/smart-cloud-hub/deploy/azure && docker compose -f docker-compose.azure.yml exec -T api python scripts/seed_azure.py
  - grep API_KEY /opt/smart-cloud-hub/deploy/azure/.env | sed 's/^/SMART-CLOUD-HUB /' > /dev/console
"""
out = os.path.join(os.path.dirname(__file__), "cloud-init.yaml")
open(out, "w").write(cloud_init)
print(out, len(cloud_init), "bayt")
