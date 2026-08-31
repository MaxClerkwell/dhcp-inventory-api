"""Backends that turn a DHCP server's on-disk state into client records."""
from __future__ import annotations

from . import dnsmasq, isc

BACKENDS = {
    "dnsmasq": dnsmasq.collect,
    "isc": isc.collect,
}


def collect(backend: str, lease_files, config_paths):
    try:
        fn = BACKENDS[backend]
    except KeyError:
        raise ValueError(
            f"unknown backend {backend!r}, expected one of {sorted(BACKENDS)}"
        ) from None
    return fn(lease_files, config_paths)
