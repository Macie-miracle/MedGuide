"""Monitored sources. Seeded DISABLED: an admin checks each site's robots.txt and terms,
then approves it (robots_checked=true, enabled=true) in the source manager.

    python -m app.seed.sources            # add or update the list, leave approval alone
    python -m app.seed.sources --approve  # development only: approve all of them
"""

import argparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models import Source
from app.models.enums import FetchMethod, SourceKind, SourceTrust

SOURCES = [
    {
        "name": "US FDA drug recalls (openFDA enforcement API)",
        "kind": SourceKind.recall_feed,
        "method": FetchMethod.api,
        "trust": SourceTrust.official,
        "region": "US",
        "url": "https://api.fda.gov/drug/enforcement.json?sort=report_date:desc&limit=50",
        "terms_note": "openFDA is public domain; no key needed under 1,000 requests a day.",
    },
    {
        "name": "US FDA MedWatch safety alerts (RSS)",
        "kind": SourceKind.regulator,
        "method": FetchMethod.rss,
        "trust": SourceTrust.official,
        "region": "US",
        "url": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/medwatch/rss.xml",
        "terms_note": "Confirm feed URL and robots.txt before enabling.",
    },
    {
        "name": "WHO Medical Product Alerts",
        "kind": SourceKind.regulator,
        "method": FetchMethod.html,
        "trust": SourceTrust.official,
        "region": None,
        "url": "https://www.who.int/teams/regulation-prequalification/incidents-and-SF/"
        "full-list-of-who-medical-product-alerts",
        "terms_note": "Confirm robots.txt and WHO terms of use before enabling.",
    },
    {
        "name": "Cambodia DDF announcements",
        "kind": SourceKind.regulator,
        "method": FetchMethod.html,
        "trust": SourceTrust.official,
        "region": "KH",
        "url": "https://www.ddfcambodia.com/",
        "terms_note": "URL to confirm with the Department of Drugs and Food before enabling.",
    },
    {
        "name": "Sample pharmacy trade news (fixture only)",
        "kind": SourceKind.shortage_list,
        "method": FetchMethod.rss,
        "trust": SourceTrust.secondary,
        "region": None,
        "url": "https://news.example.org/pharmacy/feed.xml",
        "terms_note": "Synthetic source used by tests and the sample run. Never enable live.",
    },
    {
        "name": "Sample manufacturer newsroom (fixture only)",
        "kind": SourceKind.manufacturer,
        "method": FetchMethod.html,
        "trust": SourceTrust.marketing,
        "region": None,
        "url": "https://www.example.com/newsroom/launch",
        "terms_note": "Synthetic source used by tests and the sample run. Never enable live.",
    },
]


def run(db: Session, approve: bool = False) -> int:
    n = 0
    for spec in SOURCES:
        src = db.scalar(select(Source).where(Source.name == spec["name"]))
        if src is None:
            src = Source(enabled=False, robots_checked=False, **spec)
            db.add(src)
            n += 1
        else:
            for k, v in spec.items():
                setattr(src, k, v)
        if approve:
            src.enabled = src.robots_checked = True
    db.commit()
    return n


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--approve", action="store_true", help="development only")
    a = p.parse_args()
    with SessionLocal() as s:
        print(f"added {run(s, a.approve)} sources")
