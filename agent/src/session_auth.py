"""Signed cookie sessions for the demo voice console.

The session token is an HMAC-signed payload with an expiry. It needs no
server-side state, so several backend workers can verify the same cookie when
they share ``SESSION_SECRET``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class SessionManager:
    secret: str
    ttl_seconds: int = 8 * 60 * 60
    cookie_name: str = "project25_session"
    cookie_secure: bool = False

    def issue(self) -> str:
        payload = {
            "exp": int(time.time()) + self.ttl_seconds,
            "nonce": secrets.token_hex(16),
        }
        body = (
            base64.urlsafe_b64encode(
                json.dumps(payload, separators=(",", ":")).encode("utf-8")
            )
            .decode("ascii")
            .rstrip("=")
        )
        return f"{body}.{self._signature(body)}"

    def verify(self, token: str | None) -> bool:
        if not token or "." not in token:
            return False
        body, signature = token.rsplit(".", 1)
        if not hmac.compare_digest(signature, self._signature(body)):
            return False
        try:
            padding = "=" * (-len(body) % 4)
            payload = json.loads(base64.urlsafe_b64decode(body + padding))
        except (ValueError, TypeError):
            return False
        expires = payload.get("exp") if isinstance(payload, dict) else None
        return isinstance(expires, (int, float)) and expires > time.time()

    def _signature(self, body: str) -> str:
        return hmac.new(
            self.secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256
        ).hexdigest()
