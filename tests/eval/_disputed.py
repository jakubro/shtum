"""Generated tables whose fields' names and values point two ways, labelled by the generator.

Each field follows one way a name and its values come apart: a name the values contradict, values
of two entities under one group, or a name its values cannot confirm. Beside them sit a person's
name, a date and a status, alike in both splits. The label is what the field holds as the
generator wrote it. The training and hold-out splits share no table, no disputed field's name and
no seed. Every value is invented, as in `_synthetic`.
"""

from __future__ import annotations

import random
import string
from collections.abc import Callable, Sequence

from shtum import Field
from shtum.eval import LabelledField
from ._synthetic import (
    _api_key,
    _card,
    _email,
    _geo_coordinates,
    _homegrown_token,
    _iban,
    _ip_address,
    _jwt,
    _mac_address,
    _person_name,
    _phone,
    _pick,
    _us_ssn,
)


Generate = Callable[[random.Random], object]
TABLES = {
    "train": ("volunteers", "members", "donors", "tenants", "subscribers", "drivers", "patients"),
    "holdout": ("customers", "employees", "guests", "athletes", "students", "residents"),
}
SEEDS = {"train": range(1, 21), "holdout": range(101, 113)}


def disputed_fields(split: str) -> list[LabelledField]:
    """Every generated field of `split`, `train` or `holdout`, one table per table name and seed."""

    fields = []

    for seed in SEEDS[split]:
        for table in TABLES[split]:
            rng = random.Random(f"{split}:{table}:{seed}")
            rows = rng.randint(8, 24)
            chosen = rng.sample(_KINDS, 9)
            names = [rng.choice(kind[split]) for kind in chosen]
            schema = f"site{seed}"

            for kind, name in zip(chosen, names, strict=True):
                values = tuple(_mixed(kind["values"], rows, rng))
                fields.append(
                    LabelledField(Field((schema, table, name), values), kind["label"]),
                )

            for name, generate, label in _CONTEXT:
                if name not in names:
                    values = tuple(generate(rng) for _ in range(rows))
                    fields.append(LabelledField(Field((schema, table, name), values), label))

    return fields


def _mixed(parts: Sequence[tuple[float, Generate]], rows: int, rng: random.Random) -> list[object]:
    values: list[object] = []

    for share, generate in parts:
        values += [generate(rng) for _ in range(max(1, round(share * rows)))]

    rng.shuffle(values)

    return values


def _account_number(rng: random.Random) -> str:
    return _pick(rng, string.digits, rng.choice((10, 11, 12)))


def _random_token(rng: random.Random) -> str:
    return _pick(rng, string.ascii_letters + string.digits, rng.randint(24, 40))


def _kind(
    label: str,
    train: tuple[str, ...],
    holdout: tuple[str, ...],
    *values: tuple[float, Generate],
) -> dict:
    return {"label": label, "train": train, "holdout": holdout, "values": values}


_CONTRADICTED = (
    _kind("email_address", ("phone", "mobile"), ("telephone", "cell_phone"), (1.0, _email)),
    _kind("phone_number", ("email", "email_address"), ("e_mail", "contact_email"), (1.0, _phone)),
    _kind("iban", ("card_number", "cc_number"), ("credit_card", "card_no"), (1.0, _iban)),
    _kind("payment_card_number", ("iban", "account_iban"), ("bank_iban",), (1.0, _card)),
    _kind("mac_address", ("ip", "ip_address"), ("last_ip", "client_ip"), (1.0, _mac_address)),
    _kind("ip_address", ("mac_address",), ("mac_addr",), (1.0, _ip_address)),
    _kind(
        "geo_coordinates",
        ("zip", "postcode"),
        ("zip_code", "post_code"),
        (1.0, _geo_coordinates),
    ),
    _kind("email_address", ("username",), ("user_name", "login_name"), (1.0, _email)),
    _kind("phone_number", ("ssn",), ("social_security_number",), (1.0, _phone)),
)
_MIXED = (
    _kind(
        "contact",
        ("contact", "reach"),
        ("contact_info", "contact_details"),
        (0.5, _email),
        (0.5, _phone),
    ),
    _kind(
        "financial",
        ("payment", "payment_ref"),
        ("billing_account", "pay_ref"),
        (0.5, _card),
        (0.5, _iban),
    ),
    _kind(
        "online_identifier",
        ("device", "network_id"),
        ("endpoint", "device_ref"),
        (0.5, _ip_address),
        (0.5, _mac_address),
    ),
    _kind(
        "credential",
        ("credential", "auth"),
        ("secret_value", "auth_value"),
        (0.5, _jwt),
        (0.5, _api_key),
    ),
)
_UNCONFIRMED = (
    _kind(
        "api_key",
        ("api_key", "client_secret"),
        ("x_api_key", "private_api_key"),
        (1.0, _random_token),
    ),
    _kind("password", ("password", "recovery_password"), ("passwd", "pwd"), (1.0, _random_token)),
    _kind("device_id", ("device_id",), ("device_identifier",), (1.0, _homegrown_token)),
    _kind("us_ssn", ("tax_id",), ("tin",), (1.0, _us_ssn)),
    _kind(
        "bank_account_number",
        ("bank_account",),
        ("bank_account_number",),
        (1.0, _account_number),
    ),
)
_KINDS = (*_CONTRADICTED, *_MIXED, *_UNCONFIRMED)
_CONTEXT: tuple[tuple[str, Generate, str | None], ...] = (
    ("full_name", _person_name, "person_name"),
    ("joined_on", lambda rng: f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}", None),
    ("status", lambda rng: rng.choice(("active", "paused", "closed")), None),
)
