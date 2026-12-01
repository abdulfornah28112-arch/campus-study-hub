import hashlib
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

WINDOW_SECONDS = 15 * 60
IDENTITY_LIMIT = 5
IP_LIMIT = 30

_attempts: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()
_last_cleanup = 0.0


def _key(scope: str, value: str) -> str:
    return hashlib.sha256(f"{scope}:{value}".encode("utf-8")).hexdigest()


def _prune(attempts: deque[float], now: float) -> None:
    while attempts and now - attempts[0] >= WINDOW_SECONDS:
        attempts.popleft()


def check_login_rate_limit(request: Request, identifier: str) -> tuple[str, str]:
    client_ip = request.client.host if request.client else "unknown"
    identity_key = _key("identity", f"{client_ip}:{identifier.strip().casefold()}")
    ip_key = _key("ip", client_ip)
    now = time.monotonic()
    with _lock:
        identity_attempts = _attempts.get(identity_key)
        ip_attempts = _attempts.get(ip_key)
        if identity_attempts is not None:
            _prune(identity_attempts, now)
        if ip_attempts is not None:
            _prune(ip_attempts, now)
        if (
            len(identity_attempts or ()) >= IDENTITY_LIMIT
            or len(ip_attempts or ()) >= IP_LIMIT
        ):
            raise HTTPException(
                status_code=429,
                detail="Too many unsuccessful sign-in attempts. Wait 15 minutes before trying again.",
                headers={"X-Error-Code": "LOGIN_RATE_LIMITED"},
            )
    return identity_key, ip_key


def record_failed_login(keys: tuple[str, str]) -> None:
    global _last_cleanup
    now = time.monotonic()
    with _lock:
        for key in keys:
            attempts = _attempts[key]
            _prune(attempts, now)
            attempts.append(now)
        if now - _last_cleanup >= 60:
            for key, attempts in list(_attempts.items()):
                _prune(attempts, now)
                if not attempts:
                    del _attempts[key]
            _last_cleanup = now


def clear_login_attempts(keys: tuple[str, str]) -> None:
    with _lock:
        _attempts.pop(keys[0], None)
