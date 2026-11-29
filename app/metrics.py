"""Prometheus metrikalari (monitoring tizimi uchun)."""
import time

from prometheus_client import Counter, Gauge, Histogram
from starlette.middleware.base import BaseHTTPMiddleware

REQUESTS = Counter("hub_http_requests_total", "HTTP so'rovlar soni", ["method", "path", "status"])
LATENCY = Histogram("hub_http_request_duration_seconds", "So'rov davomiyligi", ["method", "path"],
                    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5))
RESOURCES = Gauge("hub_resources", "Resurslar soni", ["provider", "kind", "status"])
MONTHLY_COST = Gauge("hub_project_monthly_cost_usd", "Loyiha oylik xarajati (taxminiy)", ["project"])
BUDGET_USED = Gauge("hub_project_budget_used_ratio", "Byudjetdan foydalanish ulushi", ["project"])
UPLOADED_BYTES = Counter("hub_uploaded_bytes_total", "Bulutga yuklangan baytlar", ["backend"])


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        LATENCY.labels(request.method, path).observe(time.perf_counter() - start)
        REQUESTS.labels(request.method, path, str(response.status_code)).inc()
        return response
