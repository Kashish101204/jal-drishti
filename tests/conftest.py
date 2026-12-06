"""Shared test fixtures.

Firebase Realtime Database emulator (F02)
-----------------------------------------
Tests that need Firebase use the local emulator with the demo project "demo-jal-drishti".
Firebase never sends "demo-" projects to real servers, so these tests need no keys and touch
no real data (project rules §5.1: tests run offline, without secrets).

* If an emulator is already listening on 127.0.0.1:9000, it is reused (for example under
  `firebase emulators:exec`, as in CI).
* Otherwise the fixture starts one with the Firebase CLI (needs Java) and stops it afterwards.
* If neither is possible, the emulator tests are SKIPPED with a reason. CI sets
  REQUIRE_EMULATOR=1, which turns that skip into a failure, so CI can never silently skip them.

Before every test the database is emptied and the rules from config/database.rules.json are
loaded, so the rules under test are always exactly the ones in the repository.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "config" / "database.rules.json"

PROJECT_ID = "demo-jal-drishti"  # "demo-" projects are emulator-only
NAMESPACE = f"{PROJECT_ID}-default-rtdb"
HOST, PORT = "127.0.0.1", 9000
STARTUP_TIMEOUT_S = 90


def _b64url(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


class Emulator:
    """Small REST helper for the Realtime Database emulator."""

    base_url = f"http://{HOST}:{PORT}"
    database_url = f"http://{HOST}:{PORT}?ns={NAMESPACE}"

    def device_token(self, device_id: str | None, uid: str = "device-uid") -> str:
        """An unsigned ID token, accepted only by the emulator, for a device account.

        `device_id` is the custom claim the security rules check (decisions.md D-022).
        Pass None for a signed-in account that has no device_id claim.
        """
        now = int(time.time())
        payload = {
            "iss": f"https://securetoken.google.com/{PROJECT_ID}",
            "aud": PROJECT_ID,
            "iat": now,
            "exp": now + 3600,
            "auth_time": now,
            "sub": uid,
            "user_id": uid,
            "firebase": {"sign_in_provider": "password", "identities": {}},
        }
        if device_id is not None:
            payload["device_id"] = device_id
        return f"{_b64url({'alg': 'none', 'typ': 'JWT'})}.{_b64url(payload)}."

    def request(
        self,
        method: str,
        path: str,
        body: object = None,
        *,
        token: str | None = None,
        admin: bool = False,
        raw: bytes | None = None,
    ) -> tuple[int, object]:
        """Send one REST request; return (HTTP status, parsed JSON body)."""
        url = f"{self.base_url}/{path.strip('/')}.json?ns={NAMESPACE}"
        if token:
            url += f"&auth={token}"
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        req = urllib.request.Request(url, data=data, method=method)
        if admin:
            req.add_header("Authorization", "Bearer owner")  # emulator admin, bypasses rules
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read() or b"null")
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read() or b"null")

    def reset(self) -> None:
        """Empty the database and load the repository's security rules."""
        status, _ = self.request("PUT", ".settings/rules", raw=RULES_PATH.read_bytes(), admin=True)
        assert status == 200, "could not load config/database.rules.json into the emulator"
        status, _ = self.request("DELETE", "", admin=True)
        assert status == 200


def _port_open() -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=0.5):
            return True
    except OSError:
        return False


def _stop(proc: subprocess.Popen) -> None:
    if os.name == "nt":  # kill the whole tree (firebase.cmd -> node -> java)
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(proc.pid, 15)
    proc.wait(timeout=30)


@pytest.fixture(scope="session")
def rtdb_emulator() -> Iterator[Emulator]:
    proc: subprocess.Popen | None = None
    if not _port_open():
        firebase, java = shutil.which("firebase"), shutil.which("java")
        if not (firebase and java):
            reason = "Firebase emulator not available (needs Firebase CLI and Java)"
            if os.environ.get("REQUIRE_EMULATOR") == "1":
                pytest.fail(reason)
            pytest.skip(reason)
        extra = {} if os.name == "nt" else {"start_new_session": True}
        proc = subprocess.Popen(
            [firebase, "emulators:start", "--only", "database", "--project", PROJECT_ID],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **extra,
        )
        deadline = time.monotonic() + STARTUP_TIMEOUT_S
        while not _port_open():
            if time.monotonic() > deadline or proc.poll() is not None:
                _stop(proc)
                pytest.fail("Firebase emulator did not start")
            time.sleep(0.5)
    try:
        yield Emulator()
    finally:
        if proc is not None:
            _stop(proc)


@pytest.fixture
def rtdb(rtdb_emulator: Emulator) -> Emulator:
    """A clean emulator database with the repository rules loaded."""
    rtdb_emulator.reset()
    return rtdb_emulator
