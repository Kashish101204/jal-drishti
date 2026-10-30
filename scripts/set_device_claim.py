"""One-time admin step: tag the device's Firebase account with its device_id (F02, D-022).

The security rules (config/database.rules.json) let an account write under
/readings/{device_id} only if its sign-in token carries the claim  device_id == that id.
The team runs this once per device, with the service-account key, from their own terminal:

    python -m scripts.set_device_claim --email <device account email> --device-id jd-node-01

The device must then sign in again (or refresh its token) for the claim to appear.
Credentials come from GOOGLE_APPLICATION_CREDENTIALS in .env; this script never prints them.
"""

from __future__ import annotations

import argparse
import re

# Firebase keys may not contain . $ # [ ] / ; we also keep ids short and space-free.
_DEVICE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def set_device_claim(auth_module, email: str, device_id: str) -> str:
    """Add the device_id custom claim to the account with this email. Returns the uid."""
    if not _DEVICE_ID.match(device_id):
        raise ValueError("device_id must be 1-64 letters, digits, '-' or '_'")
    user = auth_module.get_user_by_email(email)
    claims = dict(user.custom_claims or {})
    claims["device_id"] = device_id
    auth_module.set_custom_user_claims(user.uid, claims)
    return user.uid


def main() -> None:
    import firebase_admin
    from dotenv import load_dotenv
    from firebase_admin import auth

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--email", required=True, help="the device's Firebase sign-in email")
    parser.add_argument("--device-id", required=True, help="e.g. jd-node-01")
    args = parser.parse_args()

    load_dotenv()
    firebase_admin.initialize_app()  # uses GOOGLE_APPLICATION_CREDENTIALS
    uid = set_device_claim(auth, args.email, args.device_id)
    print(f"device_id={args.device_id} set on account uid={uid}")


if __name__ == "__main__":
    main()
