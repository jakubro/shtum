"""Marks findings whose value a standard reserves or a vendor publishes for testing."""

from __future__ import annotations

import ipaddress
import tomllib
from dataclasses import dataclass, replace
from functools import cache
from importlib import resources

from ..taxonomy import Taxonomy
from ..types import Finding


def marked(finding: Finding, text: str, taxonomy: Taxonomy) -> Finding:
    """`finding` marked special-use when the value it spans in `text` is one; a mark it has stays.

    Addresses that are not globally routable, emails at domains reserved for examples, card numbers
    payment processors publish for testing, each found under its entity or one below it, and keys
    vendors publish as examples or mark as test keys, found as any credential, are special-use.
    """

    if finding.special_use is not None:
        return finding

    reason = _reason(finding.entity, text[finding.start : finding.end], taxonomy)

    return finding if reason is None else replace(finding, special_use=reason)


@dataclass(frozen=True)
class _Lists:
    domains: frozenset[str]
    top_level: frozenset[str]
    documentation: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]
    cards: frozenset[str]
    values: frozenset[str]
    prefixes: tuple[str, ...]


def _reason(entity: str, value: str, taxonomy: Taxonomy) -> str | None:
    chain = {entity, *taxonomy.ancestors(entity)}
    lists = _lists()

    if "ip_address" in chain:
        return _address(value, lists)

    if "email_address" in chain:
        domain = value.rsplit("@", 1)[-1].rstrip(".").lower()
        reserved = domain in lists.domains or any(domain.endswith(f".{d}") for d in lists.domains)

        return (
            "reserved domain" if reserved or domain.rsplit(".", 1)[-1] in lists.top_level else None
        )

    if "payment_card_number" in chain:
        return "test card" if "".join(filter(str.isdigit, value)) in lists.cards else None

    if "credential" in chain and (value in lists.values or value.startswith(lists.prefixes)):
        return "example key"

    return None


def _address(value: str, lists: _Lists) -> str | None:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return None

    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped

    checks = (
        (address.is_loopback, "loopback address"),
        (address.is_unspecified, "unspecified address"),
        (address.is_link_local, "link-local address"),
        (any(address in network for network in lists.documentation), "documentation address"),
        (address.is_reserved, "reserved address"),
        (address.is_private, "private address"),
        (not address.is_global, "reserved address"),
    )

    return next((reason for holds, reason in checks if holds), None)


@cache
def _lists() -> _Lists:
    special = tomllib.loads(
        resources.files("shtum.detectors").joinpath("special_use.toml").read_text(encoding="utf-8"),
    )
    examples = tomllib.loads(
        resources.files("shtum.detectors").joinpath("examples.toml").read_text(encoding="utf-8"),
    )

    return _Lists(
        domains=frozenset(special["email"]["domains"]),
        top_level=frozenset(special["email"]["top_level"]),
        documentation=tuple(map(ipaddress.ip_network, special["address"]["documentation"])),
        cards=frozenset(number for entry in special["cards"] for number in entry["numbers"]),
        values=frozenset(value for entry in examples.values() for value in entry.get("values", ())),
        prefixes=tuple(
            prefix for entry in examples.values() for prefix in entry.get("prefixes", ())
        ),
    )
