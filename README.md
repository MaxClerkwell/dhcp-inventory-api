# dhcp-inventory-api

A small REST service that answers one question well: **which devices does my
network actually know about?**

It returns one JSON document built from three sources:

* **static** — reservations in the DHCP server configuration
* **dhcp** — dynamic leases the server handed out
* **neighbour** — entries in the kernel's ARP table that DHCP knows nothing
  about, i.e. devices whose address is configured on the device itself

No active scanning, no second database to keep in sync.

```bash
curl -s localhost:8000/get_all_network_clients | jq
```

```json
{
  "site": "office-lan",
  "backend": "dnsmasq",
  "generated_at": "2026-08-31T11:10:51.897087Z",
  "count": 6,
  "clients": [
    {
      "mac": "aa:bb:cc:dd:ee:10",
      "ip": "192.168.10.10",
      "hostname": "printer",
      "allocation": "static",
      "lease_expires": null,
      "active_lease": true
    },
    {
      "mac": "aa:bb:cc:dd:ee:01",
      "ip": "192.168.10.51",
      "hostname": "workshop-pi",
      "allocation": "dhcp",
      "lease_expires": "2026-08-31T18:13:20Z",
      "active_lease": true
    }
  ]
}
```

## Why read the server's files instead of scanning?

Most "what is on my network" tools sweep the subnet with ARP or ICMP. That has
three problems: it only finds devices that are powered on right now, it misses
anything that ignores pings, and it tells you nothing about intent — you cannot
see that an address is *reserved* for a device that happens to be switched off.

The DHCP server already holds the authoritative answer. It knows every
reservation an administrator configured and every lease it handed out. Reading
that state is instant, complete, and cannot be blocked by a firewalled host.

The trade-off is worth stating plainly: a lease is a record of an allocation,
**not** a heartbeat. `active_lease: true` means the server gave out an address
and it has not expired yet — the device may well be unplugged.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/get_all_network_clients` | Every known client |
| `GET` | `/get_all_network_clients?allocation=static` | Only reservations |
| `GET` | `/get_all_network_clients?allocation=dhcp` | Only dynamic leases |
| `GET` | `/get_all_network_clients?allocation=neighbour` | Only ARP entries unknown to DHCP |
| `GET` | `/health` | Liveness probe |
| `GET` | `/docs` | Interactive API documentation |
| `GET` | `/openapi.json` | Machine-readable schema |

### Response fields

| Field | Meaning |
|---|---|
| `mac` | Hardware address, lower case, colon separated |
| `ip` | IPv4 address — from the reservation, or from the lease if the reservation has none |
| `hostname` | Name the client announced, or the name given in the reservation |
| `allocation` | `static` for a configured reservation, `dhcp` for a dynamic lease, `neighbour` for an ARP entry unknown to DHCP |
| `interface` | Interface a neighbour was seen on; `null` for the other types |
| `active_lease` | Whether this client currently holds a lease |
| `lease_expires` | End of the lease; `null` for reservations and for infinite leases |

Each MAC address appears **once**. Precedence is static, then dhcp, then
neighbour — the more specific fact wins, and a device that holds a lease is not
repeated as a neighbour.

### Why the neighbour source exists

Plenty of networks have no DHCP reservations at all: servers, printers and
switches get their address configured on the device itself. The DHCP server
never hears from them, so a lease-only inventory silently omits exactly the
hosts you care most about. The ARP table is where they leave a trace.

## Quick start

The service needs to see the DHCP server's files. The simplest deployment runs
the container on the DHCP host itself and bind-mounts them read-only:

```yaml
services:
  dhcp-inventory:
    image: dhcp-inventory-api:latest
    build: .
    ports:
      - "8000:8000"
    environment:
      SITE_NAME: office-lan
      DHCP_BACKEND: dnsmasq
      DHCP_LEASE_FILES: /data/dnsmasq.leases
      DHCP_CONFIG_PATHS: /data/dnsmasq.conf:/data/dnsmasq.d
    volumes:
      - /var/lib/misc/dnsmasq.leases:/data/dnsmasq.leases:ro
      - /etc/dnsmasq.conf:/data/dnsmasq.conf:ro
      - /etc/dnsmasq.d:/data/dnsmasq.d:ro
    read_only: true
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
```

```bash
docker compose up -d
```

### Two details that are not cosmetic

**`network_mode: host` is required for the neighbour source.** `/proc/net/arp`
is per network namespace. Bind-mounting it into a bridged container does *not*
give you the host's table — you get the container's own two or three
neighbours. This is easy to miss because the endpoint still answers, just with
almost nothing in it.

**With host networking, pin the listener.** A default bind would put the port
on every interface, which on a router means the uplinks too. Set `BIND_HOST` to
an internal address and verify with `ss -lntp`.

If you do not need the neighbour source, drop `network_mode: host`, set
`INCLUDE_NEIGHBOURS=0`, and publish the port normally.

### Running it elsewhere

If the service cannot run on the DHCP host, copy the state to wherever it does.
The endpoint only ever reads, so a periodic one-way sync is enough:

```
*/5 * * * * rsync -a router:/var/lib/misc/dnsmasq.leases /srv/dhcp-state/
```

Then point `DHCP_LEASE_FILES` at `/srv/dhcp-state/dnsmasq.leases`. The data is
then as fresh as the sync interval, which for an inventory endpoint is usually
fine.

## Configuration

Everything is environment driven; nothing is compiled in.

| Variable | Default | Meaning |
|---|---|---|
| `DHCP_BACKEND` | `dnsmasq` | `dnsmasq` or `isc` |
| `DHCP_LEASE_FILES` | `/data/dnsmasq.leases:/var/lib/misc/dnsmasq.leases` | Colon-separated candidates; the first readable one wins |
| `DHCP_CONFIG_PATHS` | `/data/dnsmasq.conf:/data/dnsmasq.d:/etc/dnsmasq.conf:/etc/dnsmasq.d` | Files or directories with reservations; directories are searched recursively |
| `SITE_NAME` | `dhcp-server` | Echoed in the payload so a consumer can tell several installations apart |
| `ARP_TABLE_PATH` | `/proc/net/arp` | Kernel neighbour table; needs host networking, see below |
| `INCLUDE_NEIGHBOURS` | `1` | Set to `0` to report DHCP state only |
| `BIND_HOST` | `0.0.0.0` | Address to listen on — set this when using host networking |
| `BIND_PORT` | `8000` | Listening port |

## Supported backends

### dnsmasq

Leases come from the flat lease file, one client per line:

```
1788200000 aa:bb:cc:dd:ee:01 192.168.10.51 workshop-pi 01:aa:bb:cc:dd:ee:01
<expiry>   <mac>             <ip>          <hostname>  <client-id>
```

An expiry of `0` means an infinite lease, and `*` is written where dnsmasq has
no host name — both become `null` rather than being passed through.

Reservations come from `dhcp-host=` lines. dnsmasq accepts a great many shapes
there, and position alone does not tell you what a field is:

```
dhcp-host=aa:bb:cc:dd:ee:10,192.168.10.10,printer
dhcp-host=aa:bb:cc:dd:ee:11,set:vlan5,192.168.10.11,infinite
dhcp-host=aa:bb:cc:dd:ee:12,192.168.10.12,nas,12h
```

Fields are therefore classified by what they look like: a MAC pattern, a
parseable IP address, a `set:`/`tag:`/`id:` prefix, a lease-time token such as
`12h`, or otherwise a host name. All three lines above parse correctly.

### ISC dhcpd

Leases are stanzas in `dhcpd.leases`. The file is append-only, so the same
address appears repeatedly and the **last** stanza wins; stanzas whose
`binding state` is not `active` are skipped, so expired and freed leases never
show up as live clients.

Reservations are `host` blocks in `dhcpd.conf`:

```
host printer {
  hardware ethernet aa:bb:cc:dd:ee:10;
  fixed-address 192.168.10.10;
}
```

Comments are stripped before parsing. Debian ships dhcpd.conf with a
commented-out `host fantasia` example, and a parser that ignores `#` reports it
as a real device — with `fantasia.example.com` in the IP field. A
`fixed-address` that does not parse as an address is reported as `null` rather
than passed through.

### ARP table

`/proc/net/arp`, restricted to complete entries; incomplete lookups and the
null MAC are skipped.

### Adding another backend

Backends are plain functions. Add a module under `app/sources/` exposing
`collect(lease_files, config_paths)` that returns a list of dictionaries, then
register it in `app/sources/__init__.py`. Reuse `dnsmasq._merge()` to combine
reservations and leases so deduplication behaves identically everywhere.

## Security

The container is built to be boring: unprivileged user (uid 10001), all
capabilities dropped, read-only root filesystem, and the DHCP files opened for
reading only. Even a full compromise of the service cannot change anything
about the network.

There is deliberately **no authentication**. The service is meant for an
internal segment; if that assumption does not hold for your deployment, put it
behind a reverse proxy that terminates TLS and authenticates callers.

### Mount directories, not files

DHCP servers rewrite their lease database through a temporary file and a
rename. A bind mount of the file itself therefore pins the *old* inode: the
container keeps reading a snapshot frozen at the moment it started, and the
endpoint answers happily with stale data. Compare inode numbers if a client you
know exists never shows up:

```bash
stat -c %i /var/lib/dhcp/dhcpd.leases
docker exec <container> stat -c %i /var/lib/dhcp/dhcpd.leases
```

Mounting the containing directory read-only avoids this entirely.

## Limitations

* **IPv4 only.** dnsmasq stores IPv6 leases in the same file with a different
  layout; those lines are ignored rather than misparsed.
* **No live reachability.** See the note about leases versus heartbeats above.
  If you need to know what is actually powered on, combine this with an ARP or
  ping check — but keep the two concepts separate in your data.
* **The ARP table is a cache, not an inventory.** It holds only what the host
  has spoken to recently, and entries age out. A quiet device with a fixed
  address can be missing even though it is powered on and reachable.
* **No history.** Every request reflects the current state of the files. For
  change tracking, poll the endpoint and diff.

## Development

```bash
pip install -r requirements.txt
python -m pytest tests -q
uvicorn app.main:app --reload
```

The fixtures under `tests/fixtures/` deliberately cover the awkward cases:
reservations carrying tags and lease times, `*` as a placeholder host name,
expiry `0` meaning infinite, a reservation for a host that is currently
offline, and an ISC stanza in a non-active binding state.

## License

MIT
