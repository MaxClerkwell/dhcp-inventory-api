"""Response schema."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class NetworkClient(BaseModel):
    mac: str = Field(description="Hardware address, lower case, colon separated")
    ip: str | None = Field(default=None, description="IPv4 address")
    hostname: str | None = Field(default=None)
    allocation: Literal["static", "dhcp", "neighbour"] = Field(
        description=(
            "static = reserved in the server config, dhcp = dynamic lease, "
            "neighbour = seen in the ARP table but unknown to DHCP, i.e. an "
            "address configured on the device itself"
        )
    )
    interface: str | None = Field(
        default=None, description="Interface the neighbour was seen on"
    )
    lease_expires: datetime | None = Field(
        default=None, description="End of the lease; null for static reservations"
    )
    active_lease: bool = Field(
        default=False, description="True if this client currently holds a lease"
    )


class ClientList(BaseModel):
    site: str
    backend: str
    generated_at: datetime
    count: int
    clients: list[NetworkClient]
