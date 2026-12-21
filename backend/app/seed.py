"""Seed reference data for development and demos.

Rates created here come from the SAMPLE provider and are labelled as sample data. Replace the
provider with a licensed feed before any public launch (spec 10.6). News, events and videos are
invented samples labelled [SAMPLE].

Usage:  python -m app.seed [--admin-email you@example.com --admin-password ...]
"""

import argparse
import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models.identity import PlatformRole, User
from app.models.market import Market, RateProvider
from app.seed_content import seed_content
from app.services.rates import ingest_quote

MARKETS = [
    ("IN-NATIONAL", "India (national reference)", None, None, False),
    ("IN-MH-MUMBAI", "Mumbai (Zaveri Bazaar)", "Maharashtra", "Mumbai", True),
    ("IN-WB-KOLKATA", "Kolkata", "West Bengal", "Kolkata", True),
    ("IN-TN-CHENNAI", "Chennai", "Tamil Nadu", "Chennai", True),
    ("IN-DL-DELHI", "Delhi", "Delhi", "Delhi", True),
    ("IN-GJ-AHMEDABAD", "Ahmedabad", "Gujarat", "Ahmedabad", True),
]
# Illustrative INR per gram for fine metal. NOT market data.
BASE = {"gold": Decimal(7600), "silver": Decimal(92), "platinum": Decimal(2900)}
FINENESS = {"gold": [999, 916], "silver": [999], "platinum": [950]}


def seed(admin_email: str | None, admin_password: str | None, days: int = 30) -> None:
    rnd = random.Random(42)
    with SessionLocal() as db:
        markets = {}
        for code, name, state, city, regional in MARKETS:
            m = db.scalar(select(Market).where(Market.code == code))
            if not m:
                m = Market(code=code, name=name, state=state, city=city, is_regional=regional)
                db.add(m)
            markets[code] = m
        prov = db.scalar(select(RateProvider).where(RateProvider.code == "SAMPLE"))
        if not prov:
            prov = RateProvider(code="SAMPLE", name="Sample data (not live)",
                                licence_note="Synthetic demo data", stale_after_seconds=86400)
            db.add(prov)
        db.flush()

        now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        for code, m in markets.items():
            offset = Decimal(rnd.randint(-40, 40)) if m.is_regional else Decimal(0)
            for metal, base in BASE.items():
                price = base
                for d in range(days, -1, -1):
                    price = price * (Decimal(1) + Decimal(rnd.uniform(-0.008, 0.009)).quantize(Decimal("0.0001")))
                    for fin in FINENESS[metal]:
                        ppg = (price + offset * base / BASE["gold"]) * Decimal(fin) / Decimal(1000)
                        ingest_quote(db, prov, m, {
                            "provider_quote_id": f"{code}-{metal}-{fin}-{d}",
                            "metal": metal, "fineness": fin, "rate_type": "indicative",
                            "tax_basis": "tax_exclusive", "currency": "INR",
                            "price": (ppg * 10).quantize(Decimal("0.01")), "unit": "10g",
                            "as_of": now - timedelta(days=d),
                        })
        seed_content(db)
        if admin_email and admin_password:
            u = db.scalar(select(User).where(User.email == admin_email.lower()))
            if not u:
                u = User(email=admin_email.lower(), password_hash=hash_password(admin_password),
                         full_name="Administrator", preferences={})
                db.add(u)
            u.platform_role = PlatformRole.admin
        db.commit()
    print("Seed complete")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--admin-email")
    ap.add_argument("--admin-password")
    a = ap.parse_args()
    seed(a.admin_email, a.admin_password)
