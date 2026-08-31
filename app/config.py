"""Configuration, read from the environment.

Every deployment differs in where the DHCP server keeps its files, so nothing
is hardcoded. The defaults match a stock Debian host running dnsmasq.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _paths(name: str, default: str) -> list[str]:
    raw = os.getenv(name, default)
    return [p.strip() for p in raw.split(":") if p.strip()]


@dataclass(frozen=True)
class Settings:
    #: "dnsmasq" or "isc"
    backend: str = os.getenv("DHCP_BACKEND", "dnsmasq")

    #: Lease database(s). Colon-separated, first existing file wins per entry.
    lease_files: list[str] = field(
        default_factory=lambda: _paths(
            "DHCP_LEASE_FILES",
            "/data/dnsmasq.leases:/var/lib/misc/dnsmasq.leases",
        )
    )

    #: Files or directories holding static reservations.
    config_paths: list[str] = field(
        default_factory=lambda: _paths(
            "DHCP_CONFIG_PATHS",
            "/data/dnsmasq.conf:/data/dnsmasq.d:/etc/dnsmasq.conf:/etc/dnsmasq.d",
        )
    )

    #: Kernel neighbour table. Devices with a hand-configured address never
    #: reach the DHCP server, so this is the only place they show up.
    arp_table: str = os.getenv("ARP_TABLE_PATH", "/proc/net/arp")

    #: Whether to report neighbours that DHCP knows nothing about.
    include_neighbours: bool = os.getenv("INCLUDE_NEIGHBOURS", "1") not in ("0", "false", "no")

    #: Name reported in the payload, so a consumer can tell hosts apart.
    site: str = os.getenv("SITE_NAME", "dhcp-server")


settings = Settings()
