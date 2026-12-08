"""Synthetic labelled fields and strings, generated from a seed at test time and never committed.

Every value is invented: names from fixed lists, emails under reserved example domains, phone
numbers in ranges set aside for fiction, IP addresses in documentation networks. Social security,
card and IBAN numbers are random values that pass their validity rules: the reserved social
security numbers are the never-issued ones a detector must reject. Every credential is assembled
from parts, so no literal here reads as a live key to a secret scanner.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import random
import string
import unicodedata
import uuid
from collections.abc import Callable

from shtum import Field
from shtum.eval import LabelledField, LabelledString, Span


SEED = 20261020

_GIVEN = (
    "Ada",
    "Bram",
    "Chiara",
    "Dmitri",
    "Elif",
    "Femi",
    "Grete",
    "Hiroshi",
    "Kalani",
    "Leila",
    "Mateo",
    "Nadia",
    "Oskar",
    "Priya",
    "Quentin",
    "Rosa",
    "Sven",
    "Tamar",
    "Uma",
    "Viktor",
    "Wen",
    "Ximena",
    "Yusuf",
    "Zofia",
    "Zo" + chr(0xEB),
    "In" + chr(0xE8) + "s",
)
_FAMILY = (
    "Abara",
    "Berg",
    "Castillo",
    "Dimitrov",
    "Eze",
    "Fischer",
    "Gallo",
    "Haddad",
    "Ito",
    "Jensen",
    "Lindqvist",
    "Moreau",
    "Nakamura",
    "Okafor",
    "Petrov",
    "Quinn",
    "Silva",
    "Tanaka",
    "Unger",
    "Varga",
    "Weiss",
    "Xu",
    "Yilmaz",
    "M" + chr(0xFC) + "ller",
    "Nov" + chr(0xE1) + "k",
)
_STREETS = ("Larkspur", "Quarry", "Heron", "Juniper", "Meadow", "Kestrel", "Willow", "Lantern")
_STREET_KINDS = ("Lane", "Road", "Street", "Way", "Close", "Avenue")
_PLACES = ("Ashbury", "Dunmore", "Kelby", "Marlow Vale", "Thornfield")
_WORDS = ("telescope", "dome", "mirror", "eyepiece", "nebula", "transit", "meridian", "aperture")
_ALNUM = string.ascii_letters + string.digits
_CRYPT = _ALNUM + "./"
_B64 = _ALNUM + "+/"
_URLSAFE = _ALNUM + "-_"
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

Generate = Callable[[random.Random], object]


def synthetic_fields(seed: int = SEED, rows: int = 30) -> list[LabelledField]:
    """One labelled field per column of an invented observatory schema, `rows` values each."""

    rng = random.Random(seed)

    return [
        LabelledField(
            Field(
                path=("observatory", table, column),
                values=tuple(generate(rng) for _ in range(rows)),
                type_hint=type_hint,
            ),
            entity,
        )
        for table, column, type_hint, entity, generate in _COLUMNS
    ]


def synthetic_strings(seed: int = SEED, repeats: int = 15) -> list[LabelledString]:
    """Sentences and config lines carrying labelled values, each template filled `repeats` times."""

    rng = random.Random(seed)
    strings = []

    for _ in range(repeats):
        for template in _TEMPLATES:
            text, spans = "", []

            for part in template:
                if isinstance(part, str):
                    text += part
                    continue

                entity, generate = part
                value = str(generate(rng))

                if entity is not None:
                    spans.append(Span(len(text), len(text) + len(value), entity))

                text += value

            strings.append(LabelledString(text, tuple(spans)))

    return strings


def _luhn_digit(digits: str) -> str:
    total = 0

    for position, char in enumerate(reversed(digits)):
        value = int(char) * (2 if position % 2 == 0 else 1)
        total += value - 9 if value > 9 else value

    return str((10 - total % 10) % 10)


def _pick(rng: random.Random, alphabet: str, n: int) -> str:
    return "".join(rng.choice(alphabet) for _ in range(n))


def _ascii(name: str) -> str:
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()


def _person_name(rng: random.Random) -> str:
    return f"{rng.choice(_GIVEN)} {rng.choice(_FAMILY)}"


def _email(rng: random.Random) -> str:
    given, family = _ascii(rng.choice(_GIVEN)).lower(), _ascii(rng.choice(_FAMILY)).lower()
    domain = rng.choice(("example.org", "example.com", "example.net"))

    return f"{given}.{family}{rng.randint(1, 99)}@{domain}"


def _phone(rng: random.Random) -> str:
    line = rng.randint(0, 99)

    return rng.choice(
        (
            f"+1 202 555 01{line:02d}",
            f"(312) 555-01{line:02d}",
            f"+44 7700 900{rng.randint(0, 999):03d}",
        ),
    )


def _postal_address(rng: random.Random) -> str:
    return f"{rng.randint(1, 999)} {rng.choice(_STREETS)} {rng.choice(_STREET_KINDS)}"


def _postal_code(rng: random.Random) -> str:
    if rng.random() < 0.5:
        return f"{rng.randint(10000, 99999)}"

    letters = string.ascii_uppercase

    return (
        f"{_pick(rng, letters, 2)}{rng.randint(1, 9)} {rng.randint(1, 9)}{_pick(rng, letters, 2)}"
    )


def _date_of_birth(rng: random.Random) -> str:
    return (dt.date(1940, 1, 1) + dt.timedelta(days=rng.randint(0, 65 * 365))).isoformat()


def _us_ssn(rng: random.Random) -> str:
    area = rng.choice([a for a in range(1, 900) if a != 666])

    return f"{area:03d}-{rng.randint(1, 99):02d}-{rng.randint(1, 9999):04d}"


def _card(rng: random.Random) -> str:
    body = "4" + _pick(rng, string.digits, 14)
    number = body + _luhn_digit(body)

    return " ".join(number[i : i + 4] for i in range(0, 16, 4)) if rng.random() < 0.5 else number


def _order_number(rng: random.Random) -> str:
    body = _pick(rng, string.digits, 15)

    return body + str((int(_luhn_digit(body)) + rng.randint(1, 9)) % 10)


def _iban(rng: random.Random) -> str:
    country, bban = rng.choice(
        (
            ("DE", _pick(rng, string.digits, 18)),
            ("GB", _pick(rng, string.ascii_uppercase, 4) + _pick(rng, string.digits, 14)),
        ),
    )
    numeric = "".join(str(int(char, 36)) for char in bban + country + "00")
    iban = f"{country}{98 - int(numeric) % 97:02d}{bban}"

    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4)) if rng.random() < 0.5 else iban


def _ip_address(rng: random.Random) -> str:
    if rng.random() < 0.7:
        return f"{rng.choice(('192.0.2', '198.51.100', '203.0.113'))}.{rng.randint(1, 254)}"

    return "2001:db8:" + ":".join(f"{rng.getrandbits(16):x}" for _ in range(6))


def _mac_address(rng: random.Random) -> str:
    return ":".join(f"{rng.getrandbits(8):02x}" for _ in range(6))


def _geo_coordinates(rng: random.Random) -> str:
    return f"{rng.uniform(-60, 70):.5f}, {rng.uniform(-180, 180):.5f}"


def _password_hash(rng: random.Random) -> str:
    if rng.random() < 0.5:
        return "$2" + "b$12$" + _pick(rng, _CRYPT, 53)

    return (
        "$argon2" + "id$v=19$m=65536,t=3,p=4$" + _pick(rng, _B64, 22) + "$" + _pick(rng, _B64, 43)
    )


def _api_key(rng: random.Random) -> str:
    return "sk" + "_live_" + _pick(rng, _ALNUM, 24)


def _personal_access_token(rng: random.Random) -> str:
    return "gh" + "p_" + _pick(rng, _ALNUM, 36)


def _b64url(document: dict[str, object]) -> str:
    return base64.urlsafe_b64encode(json.dumps(document).encode()).rstrip(b"=").decode()


def _jwt(rng: random.Random) -> str:
    header = _b64url({"alg": "HS256", "typ": "JWT"})
    payload = _b64url({"sub": _pick(rng, string.digits, 6)})

    return f"{header}.{payload}.{_pick(rng, _URLSAFE, 43)}"


def _private_key(rng: random.Random) -> str:
    body = "\n".join(_pick(rng, _B64, 64) for _ in range(4))

    return "-----BEGIN " + "PRIVATE KEY-----\n" + body + "\n-----END " + "PRIVATE KEY-----"


def _password(rng: random.Random) -> str:
    return f"{rng.choice(_WORDS)}-{rng.choice(_WORDS)}-{rng.randint(10, 99)}"


def _session_id(rng: random.Random) -> str:
    return f"{rng.getrandbits(128):032x}"


def _username(rng: random.Random) -> str:
    return f"{_ascii(rng.choice(_GIVEN)).lower()}{rng.randint(1, 999)}"


def _uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def _homegrown_token(rng: random.Random) -> str:
    alphabet = rng.choice((_ALNUM, _URLSAFE))

    return rng.choice(("obs_", "dome-", "")) + _pick(rng, alphabet, rng.randint(24, 48))


def _ulid(rng: random.Random) -> str:
    moment = rng.randint(1_735_689_600_000, 1_767_225_600_000)

    return _base(moment, _CROCKFORD, 10) + _base(rng.getrandbits(80), _CROCKFORD, 16)


def _ksuid(rng: random.Random) -> str:
    seconds = rng.randint(1_735_689_600, 1_767_225_600) - 1_400_000_000

    return _base(
        (seconds << 128) | rng.getrandbits(128),
        string.digits + string.ascii_uppercase + string.ascii_lowercase,
        27,
    )


def _objectid(rng: random.Random) -> str:
    return f"{rng.randint(1_735_689_600, 1_767_225_600):08x}{rng.getrandbits(64):016x}"


def _base(value: int, alphabet: str, width: int) -> str:
    digits = ""

    while value:
        value, digit = divmod(value, len(alphabet))
        digits = alphabet[digit] + digits

    return digits.rjust(width, alphabet[0])


def _timestamp(rng: random.Random) -> str:
    moment = dt.datetime(2026, 1, 1, tzinfo=dt.UTC) + dt.timedelta(
        seconds=rng.randint(0, 25_000_000),
    )

    return moment.isoformat()


def _note(rng: random.Random) -> str:
    return f"Clear sky over {rng.choice(_PLACES)}; the {rng.choice(_WORDS)} needs a check."


_COLUMNS: tuple[tuple[str, str, str | None, str | None, Generate], ...] = (
    ("volunteer", "volunteer_id", "uuid", None, _uuid),
    ("volunteer", "full_name", "varchar(120)", "person_name", _person_name),
    ("volunteer", "email", "varchar(254)", "email_address", _email),
    ("volunteer", "phone", "varchar(32)", "phone_number", _phone),
    ("volunteer", "contact", "varchar(32)", "phone_number", _phone),
    ("volunteer", "street_address", "varchar(200)", "postal_address", _postal_address),
    ("volunteer", "postal_code", "varchar(10)", "postal_code", _postal_code),
    ("volunteer", "date_of_birth", "date", "date_of_birth", _date_of_birth),
    (
        "volunteer",
        "gender",
        "varchar(16)",
        "gender",
        lambda rng: rng.choice(("female", "male", "non-binary")),
    ),
    ("volunteer", "age", "int", "age", lambda rng: rng.randint(18, 90)),
    ("volunteer", "home_town", "varchar(80)", None, lambda rng: rng.choice(_PLACES)),
    ("volunteer", "notes", "text", None, _note),
    ("donation", "donation_id", "uuid", None, _uuid),
    ("donation", "card_number", "varchar(19)", "payment_card_number", _card),
    ("donation", "iban", "varchar(34)", "iban", _iban),
    ("donation", "ref", "varchar(34)", "iban", _iban),
    ("donation", "amount", "numeric(10,2)", None, lambda rng: round(rng.uniform(1, 500), 2)),
    ("donation", "donated_at", "timestamptz", None, _timestamp),
    (
        "donation",
        "status",
        "varchar(16)",
        None,
        lambda rng: rng.choice(("pending", "confirmed", "refunded")),
    ),
    ("account", "username", "varchar(64)", "username", _username),
    ("account", "password_hash", "varchar(128)", "password_hash", _password_hash),
    ("account", "recovery_password", "varchar(64)", "password", _password),
    ("account", "api_token", "varchar(64)", "api_key", _api_key),
    ("account", "mirror_token", "varchar(64)", "access_token", _personal_access_token),
    ("account", "session", "char(32)", "session_id", _session_id),
    ("account", "last_ip", "inet", "ip_address", _ip_address),
    ("account", "device_mac", "macaddr", "mac_address", _mac_address),
    ("account", "tax_ref", "char(11)", "us_ssn", _us_ssn),
    ("account", "is_admin", "boolean", None, lambda rng: rng.random() < 0.1),
    ("booking", "booking_id", "uuid", None, _uuid),
    (
        "booking",
        "telescope",
        "varchar(40)",
        None,
        lambda rng: f"{rng.choice(_WORDS).title()} {rng.randint(1, 12)}",
    ),
    ("booking", "site", "varchar(40)", "geo_coordinates", _geo_coordinates),
    ("booking", "order_number", "char(16)", None, _order_number),
    ("booking", "sku", "varchar(16)", None, lambda rng: f"SKU-{rng.randint(10000, 99999)}"),
    ("booking", "checksum", "char(64)", None, lambda rng: f"{rng.getrandbits(256):064x}"),
    ("booking", "col_7", "varchar(254)", "email_address", _email),
    ("booking", "signed_token", "text", "jwt", _jwt),
    ("booking", "deploy_key", "text", "private_key", _private_key),
)

_Part = str | tuple[str | None, Generate]

_TEMPLATES: tuple[tuple[_Part, ...], ...] = (
    (
        "Reach ",
        ("person_name", _person_name),
        " at ",
        ("email_address", _email),
        " or ",
        ("phone_number", _phone),
        ".",
    ),
    (
        "Ship the star chart to ",
        ("postal_address", _postal_address),
        ", ",
        ("postal_code", _postal_code),
        ".",
    ),
    (
        "Card ",
        ("payment_card_number", _card),
        " was charged ",
        (None, lambda rng: f"{rng.uniform(1, 500):.2f}"),
        ".",
    ),
    ("Wire the deposit to ", ("iban", _iban), " before the transit."),
    ("Login from ", ("ip_address", _ip_address), " on device ", ("mac_address", _mac_address), "."),
    ("Authorization: Bearer ", ("jwt", _jwt)),
    ("export ARCHIVE_TOKEN=", ("api_key", _api_key)),
    ("export MIRROR_TOKEN=", ("access_token", _personal_access_token)),
    ("SSN on file for ", ("person_name", _person_name), ": ", ("us_ssn", _us_ssn)),
    (("person_name", _person_name), " was born on ", ("date_of_birth", _date_of_birth), "."),
    ("Observing site: ", ("geo_coordinates", _geo_coordinates)),
    ("password_hash=", ("password_hash", _password_hash)),
    ("deploy key:\n", ("private_key", _private_key)),
    ("user ", ("username", _username), " reset their password to ", ("password", _password)),
    ("Order ", (None, _order_number), " shipped at ", (None, _timestamp), "."),
    ("Request ", (None, _uuid), " took ", (None, lambda rng: rng.randint(5, 900)), " ms."),
    ("Checksum ", (None, lambda rng: f"{rng.getrandbits(256):064x}"), " verified."),
    ("The dome in ", (None, lambda rng: rng.choice(_PLACES)), " opens at dusk."),
    ("relay secret: ", ("secret", _homegrown_token)),
    (
        "trace ",
        (None, _ulid),
        " batch ",
        (None, _ksuid),
        " document ",
        (None, _objectid),
        " stored.",
    ),
    (
        "Guide at /srv/observatory/charts/",
        (None, lambda rng: "-".join(rng.choice(_WORDS) for _ in range(4))),
        " for the winter sky.",
    ),
)
