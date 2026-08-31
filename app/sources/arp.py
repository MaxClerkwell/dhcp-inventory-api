"""Read the kernel's neighbour table.

Devices whose address is configured on the device itself never appear in the
DHCP server's state — it simply never hands them anything. The only trace they
leave on a router is the ARP cache, so that is where we look for them.

/proc/net/arp is a fixed-width table:

    IP address       HW type   Flags   HW address          Mask   Device
    10.42.0.5        0x1       0x2     aa:bb:cc:dd:ee:20   *      eno4

Flags bit 0x2 means the entry is complete. Incomplete entries are failed
lookups, not devices, and are skipped.
"""
from __future__ import annotations

from pathlib import Path

ATF_COM = 0x02  # entry is complete
NULL_MAC = "00:00:00:00:00:00"


def collect(arp_path: str):
    path = Path(arp_path)
    if not path.is_file():
        return []

    neighbours = []
    for line in path.read_text(errors="replace").splitlines()[1:]:  # skip header
        parts = line.split()
        if len(parts) < 6:
            continue
        ip, _hw_type, flags, mac, _mask, device = parts[:6]
        try:
            if not int(flags, 16) & ATF_COM:
                continue
        except ValueError:
            continue
        mac = mac.lower()
        if mac == NULL_MAC:
            continue
        neighbours.append({"mac": mac, "ip": ip, "device": device})
    return neighbours
