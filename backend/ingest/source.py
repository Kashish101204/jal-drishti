"""Where ingestion reads readings from (F02, blueprint §4.4).

`ReadingSource` is the small interface the worker depends on (blueprint §1.2 "pluggable
interfaces"). `FirebaseSource` implements it with the Firebase Admin SDK (P-2, decisions.md D-019).
Tests use an in-memory fake, or the real `FirebaseSource` pointed at the local emulator.
"""

from __future__ import annotations

import os
from typing import Protocol

import firebase_admin
from firebase_admin import db


class ReadingSource(Protocol):
    def device_ids(self) -> list[str]:
        """Every device that has readings."""
        ...

    def fetch(self, device_id: str, start_key: str, limit: int) -> list[tuple[str, dict]]:
        """Up to `limit` (key, record) pairs with key >= start_key, in Firebase key order.

        Keys compare as strings, like Firebase. Valid keys are 10-digit epoch seconds, so for
        them string order is time order.
        """
        ...


class FirebaseSource:
    """Reads /readings with the Admin SDK. The Admin SDK bypasses security rules (§4.3)."""

    def __init__(self, app: firebase_admin.App) -> None:
        self._app = app

    def device_ids(self) -> list[str]:
        # shallow=True downloads only the device keys, not every reading.
        keys = db.reference("readings", app=self._app).get(shallow=True) or {}
        return sorted(keys)

    def fetch(self, device_id: str, start_key: str, limit: int) -> list[tuple[str, dict]]:
        query = (
            db.reference(f"readings/{device_id}", app=self._app)
            .order_by_key()
            .start_at(start_key)
            .limit_to_first(limit)
        )
        return sorted((query.get() or {}).items())


def create_app_from_env(name: str = "jal-drishti-ingest") -> firebase_admin.App:
    """Initialise firebase-admin from environment variable NAMES listed in .env.example.

    Credentials come from GOOGLE_APPLICATION_CREDENTIALS (the service-account file, kept outside
    the repository); the library reads that file itself. If FIREBASE_DATABASE_EMULATOR_HOST is
    set, the SDK talks to the local emulator and no credentials are used.
    """
    options = {"databaseURL": os.environ["FIREBASE_DATABASE_URL"]}
    project_id = os.environ.get("FIREBASE_PROJECT_ID")
    if project_id:
        options["projectId"] = project_id
    return firebase_admin.initialize_app(options=options, name=name)
