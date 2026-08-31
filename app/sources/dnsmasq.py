"""Read dnsmasq state.

Leases live in a flat file, one client per line:

    1735689600 aa:bb:cc:dd:ee:01 192.168.10.51 workshop-pi 01:aa:bb:cc:dd:ee:01
    <expiry>   <mac>             <ip>          <hostname>  <client-id>

Static reservations are `dhcp-host=` lines in the config. dnsmasq accepts a
lot of shapes here, e.g.

    dhcp-host=aa:bb:cc:dd:ee:10,192.168.10.10,printer
    dhcp-host=aa:bb:cc:dd:ee:11,set:vlan5,192.168.10.11,infinite

so the fields are classified by what they look like rather than by position.
"""
from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timezone
from pathlib import Path

MAC_RE = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$", re.I)


def _iter_config_files(config_paths):
    for raw in config_paths:
        path = Path(raw)
        if path.is_dir():
            yield from sorted(p for p in path.rglob("*") if p.is_file())
        elif path.is_file():
            yield path


def _parse_leases(lease_files):
    leases = {}
    for raw in lease_files:
        path = Path(raw)
        if not path.is_file():
            continue
        for line in path.read_text(errors="replace").splitlines():
            parts = line.split()
            if len(parts) < 4:
                continue
            expiry, mac, ip, hostname = parts[0], parts[1].lower(), parts[2], parts[3]
            if not MAC_RE.match(mac):
                continue
            try:
                ts = int(expiry)
            except ValueError:
                continue
            leases[mac] = {
                "ip": ip,
                "hostname": None if hostname == "*" else hostname,
                # 0 means "infinite" in dnsmasq's lease file
                "expires": datetime.fromtimestamp(ts, timezone.utc) if ts else None,
            }
        break  # first readable lease file wins
    return leases


def _parse_static(config_paths):
    static = {}
    for path in _iter_config_files(config_paths):
        for line in path.read_text(errors="replace").splitlines():
            line = line.strip()
            if not line.startswith("dhcp-host="):
                continue
            mac = None
            ip = None
            name = None
            for field in line[len("dhcp-host="):].split(","):
                field = field.strip()
                if MAC_RE.match(field):
                    mac = field.lower()
                elif field.startswith(("set:", "tag:", "id:")):
                    continue
                elif field in ("infinite", "ignore"):
                    continue
                else:
                    try:
                        ipaddress.ip_address(field)
                    except ValueError:
                        # a lease time like 12h, or the host name
                        if not re.fullmatch(r"\d+[smhdw]?", field):
                            name = field
                    else:
                        ip = field
            if mac:
                static[mac] = {"ip": ip, "hostname": name}
    return static


def collect(lease_files, config_paths):
    return _merge(_parse_static(config_paths), _parse_leases(lease_files))


def _merge(static, leases):
    """Combine both views. A reserved client that is online appears once,
    marked static, but with its lease flagged as active."""
    clients = []
    for mac, entry in sorted(static.items()):
        lease = leases.pop(mac, None)
        clients.append(
            {
                "mac": mac,
                "ip": entry["ip"] or (lease or {}).get("ip"),
                "hostname": entry["hostname"] or (lease or {}).get("hostname"),
                "allocation": "static",
                "lease_expires": None,
                "active_lease": lease is not None,
            }
        )
    for mac, lease in sorted(leases.items()):
        clients.append(
            {
                "mac": mac,
                "ip": lease["ip"],
                "hostname": lease["hostname"],
                "allocation": "dhcp",
                "lease_expires": lease["expires"],
                "active_lease": True,
            }
        )
    return clients
