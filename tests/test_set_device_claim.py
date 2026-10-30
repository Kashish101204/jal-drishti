"""Tests for the device identity script (F02, decisions.md D-022), using a fake auth module."""

from dataclasses import dataclass, field

import pytest

from scripts.set_device_claim import set_device_claim


@dataclass
class FakeUser:
    uid: str
    custom_claims: dict | None = None


@dataclass
class FakeAuth:
    user: FakeUser
    calls: list = field(default_factory=list)

    def get_user_by_email(self, email: str) -> FakeUser:
        return self.user

    def set_custom_user_claims(self, uid: str, claims: dict) -> None:
        self.calls.append((uid, claims))


def test_sets_device_id_claim_and_keeps_existing_claims():
    auth = FakeAuth(FakeUser("uid-1", {"role": "x"}))
    uid = set_device_claim(auth, "device@example.com", "jd-node-01")
    assert uid == "uid-1"
    assert auth.calls == [("uid-1", {"role": "x", "device_id": "jd-node-01"})]


@pytest.mark.parametrize("bad_id", ["", "jd/node", "jd.node", "a" * 65, "jd node"])
def test_rejects_ids_that_are_not_valid_firebase_keys(bad_id):
    auth = FakeAuth(FakeUser("uid-1"))
    with pytest.raises(ValueError):
        set_device_claim(auth, "device@example.com", bad_id)
    assert auth.calls == []
