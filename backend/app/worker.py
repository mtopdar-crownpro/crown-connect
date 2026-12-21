"""Send queued push notifications.

Usage:  python -m app.worker [--once]
"""

import argparse
import logging
import time

from app.core.db import SessionLocal
from app.services.notifications import StubPushSender, dispatch_due

log = logging.getLogger(__name__)

POLL_SECONDS = 10


def run_once() -> int:
    with SessionLocal() as db:
        return dispatch_due(db, StubPushSender())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="Send what is due, then exit")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            run_once()
        except Exception:
            if a.once:
                raise
            log.exception("push dispatch failed; retrying")
        if a.once:
            break
        time.sleep(POLL_SECONDS)
