"""SmsChannel: adapter stub, disabled by default (F10, blueprint §9.1, §9.7).

SMS is the deployment path, not part of the pilot: bulk SMS in India needs DLT registration,
sender IDs and approved templates (§9.7), through a provider or an Android SMS gateway. This stub
keeps the AlertChannel slot so the adapter can be added later without touching the engine.
Sending through it always fails with a clear reason; it never contacts any service.
"""

from __future__ import annotations

from backend.alerts.channels.base import DeliveryResult, DeliveryStatus


class SmsChannel:
    enabled = False

    async def send(self, recipient_id: str, text: str, *, lang: str) -> DeliveryResult:
        return DeliveryResult(
            DeliveryStatus.FAILED,
            0,
            "SMS channel is disabled (stub; needs a DLT-registered provider, blueprint §9.7)",
        )
