import ipaddress
import logging
import os
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlmodel import Session, col, delete, func, select

from app.database import engine
from app.models.rate_limit import RateLimitEvent

logger = logging.getLogger(__name__)
IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

REQUEST_LIMIT = 5
LOGIN_IP_LIMIT = 60
LOGIN_FAIL_LIMIT = 5
LOGIN_FAIL_IP_LIMIT = 15
VERIFY_IP_LIMIT = 30
VERIFY_FAIL_IP_LIMIT = 10
PAYMENT_IP_LIMIT = 40
PAYMENT_USER_LIMIT = 15

WINDOW_SECONDS = 600


def check_rate_limit(
    key: str,
    limit: int = REQUEST_LIMIT,
    window_seconds: int = WINDOW_SECONDS,
    record: bool = True,
) -> bool:
    """Return True when key has reached limit within window_seconds; optionally record a hit."""
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(seconds=window_seconds)

    with Session(engine) as session:
        session.exec(
            delete(RateLimitEvent).where(
                col(RateLimitEvent.created_at) <= window_start
            )
        )
        recent_count = session.exec(
            select(func.count())
            .select_from(RateLimitEvent)
            .where(
                RateLimitEvent.ip_address == key,
                col(RateLimitEvent.created_at) > window_start,
            )
        ).one()

        if recent_count >= limit:
            session.commit()
            return True

        if record:
            session.add(RateLimitEvent(ip_address=key, created_at=now))
        session.commit()
        return False


def is_rate_limited(ip_address: str) -> bool:
    return check_rate_limit(ip_address)


def _parse_ip(value: str) -> IPAddress | None:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _get_trusted_proxy_networks() -> tuple[IPNetwork, ...]:
    raw_value = os.getenv("TRUSTED_PROXY_IPS", "")
    networks: list[IPNetwork] = []
    for entry in raw_value.split(","):
        cleaned = entry.strip()
        if not cleaned:
            continue
        try:
            networks.append(ipaddress.ip_network(cleaned, strict=False))
        except ValueError:
            logger.warning("Ignoring invalid TRUSTED_PROXY_IPS entry: %s", cleaned)
    return tuple(networks)


def _is_trusted_ip(ip: IPAddress, trusted_networks: tuple[IPNetwork, ...]) -> bool:
    return any(ip in network for network in trusted_networks)


def get_client_ip(request: Request) -> str:
    """Resolve the client IP, honoring X-Forwarded-For only from configured trusted proxies."""
    peer_host = request.client.host if request.client else ""
    if not peer_host:
        return "unknown"

    peer_ip = _parse_ip(peer_host)
    if peer_ip is None:
        return peer_host

    trusted_networks = _get_trusted_proxy_networks()
    if not _is_trusted_ip(peer_ip, trusted_networks):
        return str(peer_ip)

    forwarded_values = request.headers.getlist("x-forwarded-for")
    if not forwarded_values:
        return str(peer_ip)

    forwarded_for = ",".join(forwarded_values)
    for raw_hop in reversed(forwarded_for.split(",")):
        hop_ip = _parse_ip(raw_hop)
        if hop_ip is None:
            return str(peer_ip)
        if not _is_trusted_ip(hop_ip, trusted_networks):
            return str(hop_ip)

    return str(peer_ip)
