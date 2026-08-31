"""Read ISC dhcpd state.

Leases are stanzas in dhcpd.leases:

    lease 192.168.10.51 {
      starts 4 2026/08/31 10:00:00;
      ends 4 2026/08/31 22:00:00;
      binding state active;
      hardware ethernet aa:bb:cc:dd:ee:01;
      client-hostname "workshop-pi";
    }

The file is append-only, so the same address can appear many times; the last
stanza wins. Static reservations are `host` blocks in dhcpd.conf:

    host printer {
      hardware ethernet aa:bb:cc:dd:ee:10;
      fixed-address 192.168.10.10;
    }
"""
from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timezone
from pathlib import Path

LEASE_RE = re.compile(r"lease\s+(?P<ip>\d+\.\d+\.\d+\.\d+)\s*\{(?P<body>[^}]*)\}", re.S)
HOST_RE = re.compile(r"host\s+(?P<name>[\w.-]+)\s*\{(?P<body>[^}]*)\}", re.S)
MAC_RE = re.compile(r"hardware\s+ethernet\s+([0-9a-f:]{17})\s*;", re.I)
ENDS_RE = re.compile(r"ends\s+\d+\s+(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s*;")
STATE_RE = re.compile(r"binding\s+state\s+(\w+)\s*;")
NAME_RE = re.compile(r'client-hostname\s+"([^"]*)"\s*;')
FIXED_RE = re.compile(r"fixed-address\s+([^;]+);")


def _strip_comments(text: str) -> str:
    """Remove `#` comments.

    Without this the commented-out `host fantasia` example that Debian ships
    in dhcpd.conf is parsed as a real reservation.
    """
    out = []
    for line in text.splitlines():
        in_quotes = False
        for i, ch in enumerate(line):
            if ch == '"':
                in_quotes = not in_quotes
            elif ch == "#" and not in_quotes:
                line = line[:i]
                break
        out.append(line)
    return "\n".join(out)


def _iter_files(paths):
    for raw in paths:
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
        text = _strip_comments(path.read_text(errors="replace"))
        for m in LEASE_RE.finditer(text):
            body = m.group("body")
            mac_m = MAC_RE.search(body)
            if not mac_m:
                continue
            state_m = STATE_RE.search(body)
            if state_m and state_m.group(1) != "active":
                continue
            ends_m = ENDS_RE.search(body)
            expires = None
            if ends_m:
                expires = datetime.strptime(
                    ends_m.group(1), "%Y/%m/%d %H:%M:%S"
                ).replace(tzinfo=timezone.utc)
            name_m = NAME_RE.search(body)
            # later stanzas supersede earlier ones
            leases[mac_m.group(1).lower()] = {
                "ip": m.group("ip"),
                "hostname": name_m.group(1) if name_m and name_m.group(1) else None,
                "expires": expires,
            }
        break
    return leases


def _parse_static(config_paths):
    static = {}
    for path in _iter_files(config_paths):
        text = _strip_comments(path.read_text(errors="replace"))
        for m in HOST_RE.finditer(text):
            body = m.group("body")
            mac_m = MAC_RE.search(body)
            if not mac_m:
                continue
            fixed_m = FIXED_RE.search(body)
            ip = None
            if fixed_m:
                # fixed-address may name a host instead of an address; only
                # report it when it really is one.
                candidate = fixed_m.group(1).strip()
                try:
                    ipaddress.ip_address(candidate)
                except ValueError:
                    pass
                else:
                    ip = candidate
            static[mac_m.group(1).lower()] = {
                "ip": ip,
                "hostname": m.group("name"),
            }
    return static


def collect(lease_files, config_paths):
    from .dnsmasq import _merge

    return _merge(_parse_static(config_paths), _parse_leases(lease_files))
