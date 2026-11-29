"""Narxlar katalogi (On-Demand, Linux, AQSh-Sharq mintaqasi, USD/soat).

Manba: provayderlar narx sahifalari va narx agregatorlari, 2026-yil.
Saqlash xizmatlari uchun narx 1 GB/oy ni 730 soatga bo'lib olingan.
"""

HOURS_PER_MONTH = 730

CATALOG: dict[tuple[str, str], float] = {
    # Virtual mashinalar
    ("aws", "t3.micro"): 0.0104,
    ("aws", "t3.small"): 0.0208,
    ("azure", "B1s"): 0.0104,
    ("azure", "B1ms"): 0.0207,
    ("gcp", "e2-micro"): 0.0084,
    ("gcp", "e2-small"): 0.0168,
    # Boshqariladigan PostgreSQL
    ("aws", "db.t4g.micro"): 12.41 / HOURS_PER_MONTH,
    ("azure", "pg-B1ms"): 14.60 / HOURS_PER_MONTH,
    ("gcp", "db-f1-micro"): 11.32 / HOURS_PER_MONTH,
}

# Obyektli saqlash, USD per GB/oy (hot/standard)
STORAGE_PER_GB_MONTH = {"aws": 0.023, "azure": 0.018, "gcp": 0.020}


def hourly_price(provider: str, kind: str, size: str) -> float:
    if kind == "storage":
        gb = float(size.upper().replace("GB", "").strip() or 0)
        return round(gb * STORAGE_PER_GB_MONTH[provider] / HOURS_PER_MONTH, 6)
    return CATALOG.get((provider, size), 0.0)


def cheapest_alternative(kind: str, size: str, provider: str) -> tuple[str, float] | None:
    """Shu sinfdagi eng arzon muqobil provayderni topadi (oddiy evristika)."""
    if kind == "storage":
        best = min(STORAGE_PER_GB_MONTH, key=STORAGE_PER_GB_MONTH.get)
        return (best, STORAGE_PER_GB_MONTH[best]) if best != provider else None
    current = CATALOG.get((provider, size))
    if current is None:
        return None
    same_class = [(p, s, c) for (p, s), c in CATALOG.items()
                  if p != provider and abs(c - current) / current < 0.45 and _same_kind(s, size)]
    if not same_class:
        return None
    p, s, c = min(same_class, key=lambda x: x[2])
    return (f"{p}:{s}", c) if c < current else None


def _same_kind(a: str, b: str) -> bool:
    is_db = lambda s: s.startswith(("db", "pg"))
    return is_db(a) == is_db(b)
