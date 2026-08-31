from pathlib import Path

from app.sources import collect

FIX = Path(__file__).parent / "fixtures"


def _by_mac(clients):
    return {c["mac"]: c for c in clients}


def test_dnsmasq_merges_static_and_dynamic():
    clients = collect("dnsmasq", [str(FIX / "dnsmasq.leases")], [str(FIX / "dnsmasq.conf")])
    by_mac = _by_mac(clients)

    # three reservations plus three dynamic leases, the reserved printer
    # must not show up twice
    assert len(clients) == 6
    assert sum(c["allocation"] == "static" for c in clients) == 3

    printer = by_mac["aa:bb:cc:dd:ee:10"]
    assert printer["allocation"] == "static"
    assert printer["active_lease"] is True
    assert printer["lease_expires"] is None

    # "set:vlan5" and "infinite" are options, not host names
    assert by_mac["aa:bb:cc:dd:ee:11"]["hostname"] is None
    # "12h" is a lease time, "nas" is the name
    assert by_mac["aa:bb:cc:dd:ee:12"]["hostname"] == "nas"

    # a reserved-but-offline client is still listed
    assert by_mac["aa:bb:cc:dd:ee:11"]["active_lease"] is False

    # dnsmasq writes "*" when it has no name
    assert by_mac["aa:bb:cc:dd:ee:02"]["hostname"] is None
    # expiry 0 means infinite
    assert by_mac["aa:bb:cc:dd:ee:03"]["lease_expires"] is None


def test_isc_skips_inactive_leases():
    clients = collect("isc", [str(FIX / "dhcpd.leases")], [str(FIX / "dhcpd.conf")])
    by_mac = _by_mac(clients)

    assert "aa:bb:cc:dd:ee:99" not in by_mac  # binding state free
    assert by_mac["aa:bb:cc:dd:ee:01"]["ip"] == "192.168.10.51"
    assert by_mac["aa:bb:cc:dd:ee:10"]["allocation"] == "static"


def test_missing_files_are_not_fatal():
    assert collect("dnsmasq", ["/nonexistent"], ["/nonexistent"]) == []


def test_unknown_backend_rejected():
    try:
        collect("nope", [], [])
    except ValueError as exc:
        assert "nope" in str(exc)
    else:
        raise AssertionError("expected ValueError")
