"""REST interface over the DHCP server's client list."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query

from .config import settings
from .models import ClientList, NetworkClient
from .sources import collect

app = FastAPI(
    title="Network client inventory",
    description=(
        "Reports every device the DHCP server knows about, both statically "
        "reserved and dynamically leased."
    ),
    version="1.0.0",
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/get_all_network_clients", response_model=ClientList)
def get_all_network_clients(
    allocation: str | None = Query(
        default=None,
        pattern="^(static|dhcp)$",
        description="Optional filter: return only static reservations or only leases",
    ),
) -> ClientList:
    try:
        raw = collect(settings.backend, settings.lease_files, settings.config_paths)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=503, detail=f"cannot read DHCP state: {exc}"
        ) from exc

    if allocation:
        raw = [c for c in raw if c["allocation"] == allocation]

    return ClientList(
        site=settings.site,
        backend=settings.backend,
        generated_at=datetime.now(timezone.utc),
        count=len(raw),
        clients=[NetworkClient(**c) for c in raw],
    )
