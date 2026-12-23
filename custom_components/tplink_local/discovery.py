"""Only allow stock TP-Link discovery forms for supported local devices."""

import re
from collections import Counter
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network

PRIVATE = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def networks(value: str) -> tuple[IPv4Network, ...]:
    """Blank accepts private addresses only. Explicit scopes must be valid CIDRs."""
    if not value.strip():
        return PRIVATE
    parts = value.split(",")
    if len(parts) > 16:
        raise ValueError("Too many networks")
    result = tuple(IPv4Network(piece.strip()) for piece in parts)
    if any(not any(net.subnet_of(block) for block in PRIVATE) for net in result):
        raise ValueError("Use private addresses")
    return result


MODELS = re.compile(r"(?:HS|KS|KP|KL|EP|ES|S|P|L)[0-9]{2,4}[A-Z0-9]{0,5}")
MAC = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}")


@dataclass(frozen=True)
class Device:
    flow: str
    mac: str
    host: str
    model: str
    auth: bool

    @property
    def label(self):
        return f"{self.model} · {self.host} · {self.mac}"


def candidates(flows, entries, scope=""):
    allowed = networks(scope)
    known = {e.unique_id for e in entries}
    addresses = {e.data.get("host") for e in entries}
    found = []
    for flow in flows:
        ctx = flow.get("context") or {}
        step = flow.get("step_id")
        if (
            flow.get("handler") != "tplink"
            or ctx.get("source") not in ("integration_discovery", "dhcp")
            or step not in ("discovery_auth_confirm", "discovery_confirm")
        ):
            continue
        parts = ctx.get("title_placeholders") or {}
        if not isinstance(parts, dict) or not flow.get("flow_id"):
            continue
        mac = str(ctx.get("unique_id")).lower()
        host, model = str(parts.get("host")), str(parts.get("model"))
        if (
            not MAC.fullmatch(mac)
            or int(mac[:2], 16) & 1
            or mac == "00:00:00:00:00:00"
            or not MODELS.fullmatch(model)
            or mac in known
            or host in addresses
        ):
            continue
        try:
            ip = IPv4Address(host)
        except ValueError:
            continue
        if not any(
            ip in net
            and (
                net.prefixlen >= 31
                or ip not in (net.network_address, net.broadcast_address)
            )
            for net in allowed
        ):
            continue
        found.append(
            Device(flow["flow_id"], mac, host, model, step == "discovery_auth_confirm")
        )
    # Fail closed on ambiguous identities, including two flows for the same address.
    by_mac = Counter(d.mac for d in found)
    by_host = Counter(d.host for d in found)
    return {d.flow: d for d in found if by_mac[d.mac] == by_host[d.host] == 1}
