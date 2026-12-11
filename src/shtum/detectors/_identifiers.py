"""National identity and tax numbers: each one's grammar, and its issuer's check where it has one.

A number whose check a random string passes too rarely to mislead - a check letter beside its
digits, a birth number written with its slash, a NIR written in its groups, a Norwegian number's
two check digits - is found alone. One whose written form other numbers share - a bare run of
digits, six digits, a hyphen and four - and whose check a random number passes one time in ten to
a hundred is found only after a word naming it, as is a card number with no public check at all,
which only its letters and digits prove.
"""

from __future__ import annotations

import re
import string
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date


__all__ = ["DE_CARD", "IDENTIFIERS", "IT_TAX_CODE", "Identifier", "luhn"]


@dataclass(frozen=True)
class Identifier:
    """A country's number: the entity it is, how it is written, its check, and the words naming it.

    `context` is None for a number its check proves alone; otherwise the number counts only where
    `context` matches just before it, unless it is written as `alone` matches whole. `checked` is
    False for a number its grammar alone proves, which carries no check.
    """

    name: str
    entity: str
    pattern: re.Pattern[str]
    valid: Callable[[str], bool]
    context: re.Pattern[str] | None = None
    alone: re.Pattern[str] | None = None
    checked: bool = True


def luhn(digits: str) -> bool:
    """Whether `digits` pass the Luhn check, as card numbers and Swedish personnummer do."""

    total = 0

    for position, char in enumerate(reversed(digits)):
        value = int(char) * (2 if position % 2 else 1)
        total += value - 9 if value > 9 else value

    return total % 10 == 0


def _pesel(written: str) -> bool:
    digits = [int(char) for char in written]
    weighted = sum(w * d for w, d in zip((1, 3, 7, 9, 1, 3, 7, 9, 1, 3), digits, strict=False))
    month = int(written[2:4])
    offset = month // 20 * 20

    return (10 - weighted % 10) % 10 == digits[10] and _is_date(
        _PESEL_CENTURIES[offset] + int(written[:2]),
        month - offset,
        int(written[4:6]),
    )


def _birth_number(written: str) -> bool:
    number = written.replace("/", "")
    year, month, day = int(number[:2]), int(number[2:4]), int(number[4:6])
    month -= 50 if month > 50 else 0
    month -= 20 if month > 20 else 0
    remainder = int(number[:9]) % 11

    return (int(number) % 11 == 0 or (remainder == 10 and number[9] == "0")) and _is_date(
        1900 + year if year >= 54 else 2000 + year,
        month,
        day,
    )


def _dni(written: str) -> bool:
    compact = written.replace("-", "")
    digits = str("XYZ".index(compact[0])) + compact[1:-1] if compact[0] in "XYZ" else compact[:-1]

    return compact[-1] == _DNI_LETTERS[int(digits) % 23]


def _nino(written: str) -> bool:
    return written[:2] not in _NINO_REFUSED


def _codice_fiscale(written: str) -> bool:
    day = int(written[9:11].translate(_OMOCODIA))
    odd = sum(_CF_ODD[char] for char in written[0:15:2])
    even = sum(int(char) if char.isdigit() else ord(char) - ord("A") for char in written[1:15:2])

    return (1 <= day <= 31 or 41 <= day <= 71) and written[15] == chr(
        ord("A") + (odd + even) % 26,
    )


def _nir(written: str) -> bool:
    compact = written.replace(" ", "")
    month = int(compact[3:5])
    body = compact[:5] + compact[5:7].replace("2A", "19").replace("2B", "18") + compact[7:13]

    return month not in _NIR_NO_MONTH and 97 - int(body) % 97 == int(compact[13:])


def _ppsn(written: str) -> bool:
    total = sum(int(d) * w for d, w in zip(written[:7], range(8, 1, -1), strict=True))

    if len(written) == 9:
        total += 9 * (0 if written[8] == "W" else ord(written[8]) - ord("A") + 1)

    return written[7] == _PPSN_LETTERS[total % 23]


def _steuer_id(written: str) -> bool:
    digits = written.replace(" ", "")
    counts = Counter(digits[:10])
    repeated = [digit for digit, count in counts.items() if count > 1]

    if len(repeated) != 1 or counts[repeated[0]] > 3 or repeated[0] * 3 in digits[:10]:
        return False

    product = 10

    for digit in digits[:10]:
        total = (int(digit) + product) % 10 or 10
        product = total * 2 % 11

    return (11 - product) % 10 == int(digits[10])


def _nif(written: str) -> bool:
    weighted = sum(int(d) * w for d, w in zip(written[:8], range(9, 1, -1), strict=True))
    remainder = weighted % 11

    return int(written[8]) == (0 if remainder < 2 else 11 - remainder)


def _bsn(written: str) -> bool:
    weighted = sum(int(d) * w for d, w in zip(written[:8], range(9, 1, -1), strict=True))

    return int(written) > 0 and (weighted - int(written[8])) % 11 == 0


def _personnummer(written: str) -> bool:
    digits = written.replace("-", "").replace("+", "")[-10:]
    day = int(digits[4:6])

    return luhn(digits) and any(
        _is_date(century + int(digits[:2]), int(digits[2:4]), day - 60 if day > 60 else day)
        for century in (1900, 2000)
    )


def _hetu(written: str) -> bool:
    century = _HETU_CENTURIES[written[6]]

    return _is_date(century + int(written[4:6]), int(written[2:4]), int(written[:2])) and (
        written[10] == _HETU_CHECKS[int(written[:6] + written[7:10]) % 31]
    )


def _fodselsnummer(written: str) -> bool:
    digits = [int(char) for char in written]
    first = _mod11_check(digits[:9], (3, 7, 6, 1, 8, 9, 4, 5, 2))
    second = _mod11_check([*digits[:9], first], (5, 4, 3, 2, 7, 6, 5, 4, 3, 2))
    day, month = digits[0] * 10 + digits[1], digits[2] * 10 + digits[3]
    day -= 40 if day > 40 else 0
    month -= 40 if month > 40 else 0

    return (first, second) == (digits[9], digits[10]) and any(
        _is_date(century + int(written[4:6]), month, day) for century in (1900, 2000)
    )


def _cpr(written: str) -> bool:
    digits = written.replace("-", "")

    return any(
        _is_date(century + int(digits[4:6]), int(digits[2:4]), int(digits[:2]))
        for century in (1900, 2000)
    )


def _sin(written: str) -> bool:
    return luhn(written.replace(" ", "").replace("-", ""))


def _tfn(written: str) -> bool:
    digits = written.replace(" ", "")
    weights = _TFN_WEIGHTS[len(digits)]

    return sum(int(d) * w for d, w in zip(digits, weights, strict=True)) % 11 == 0


def _cpf(written: str) -> bool:
    digits = [int(char) for char in written if char.isdigit()]
    first = sum(d * w for d, w in zip(digits[:9], range(10, 1, -1), strict=True)) * 10 % 11 % 10
    second = sum(d * w for d, w in zip(digits[:10], range(11, 1, -1), strict=True)) * 10 % 11 % 10

    return len(set(digits)) > 1 and (first, second) == (digits[9], digits[10])


def _aadhaar(written: str) -> bool:
    check = 0

    for position, char in enumerate(reversed(written.replace(" ", ""))):
        check = _VERHOEFF_PRODUCT[check][_VERHOEFF_PERMUTED[position % 8][int(char)]]

    return check == 0


def _pan(written: str) -> bool:
    return written[3] == "P"


def _icao(written: str) -> bool:
    weights = (7, 3, 1)
    total = sum(int(char, 36) * weights[index % 3] for index, char in enumerate(written[:9]))

    return total % 10 == int(written[9])


def _cartao_cidadao(written: str) -> bool:
    total = 0

    for position, char in enumerate(reversed(written.replace(" ", ""))):
        value = int(char, 36)

        if position % 2:
            value = 2 * value - 9 if value > 4 else 2 * value

        total += value

    return total % 10 == 0


def _by_grammar(written: str) -> bool:
    return True


def _mod11_check(digits: list[int], weights: tuple[int, ...]) -> int:
    check = 11 - sum(d * w for d, w in zip(digits, weights, strict=True)) % 11

    return 0 if check == 11 else check


def _is_date(year: int, month: int, day: int) -> bool:
    try:
        date(year, month, day)
    except ValueError:
        return False

    return True


def _dihedral(j: int, k: int) -> int:
    if j < 5:
        return (j + k) % 5 if k < 5 else 5 + (j + k) % 5

    return 5 + (j - k) % 5 if k < 5 else (j - k) % 5


def _permutations() -> list[list[int]]:
    rows = [list(range(10))]

    for _ in range(7):
        rows.append([rows[-1][_VERHOEFF_STEP[n]] for n in range(10)])

    return rows


def _letters_but(refused: str) -> str:
    return "[" + "".join(sorted(set(string.ascii_uppercase) - set(refused))) + "]"


def _named(*words: str) -> re.Pattern[str]:
    return re.compile(r"(?i)(?<![^\W_])(?:" + "|".join(words) + r")(?![^\W_])")


_PESEL_CENTURIES = {0: 1900, 20: 2000, 40: 2100, 60: 2200, 80: 1800}
_DNI_LETTERS = (
    "T", "R", "W", "A", "G", "M", "Y", "F", "P", "D", "X", "B",
    "N", "J", "Z", "S", "Q", "V", "H", "L", "C", "K", "E",
)  # fmt: skip
_NINO_REFUSED = frozenset({"BG", "GB", "KN", "NK", "NT", "TN", "ZZ"})
_OMOCODIA = str.maketrans("LMNPQRSTUV", string.digits)
_CF_ODD = dict(
    zip(
        "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        (1, 0, 5, 7, 9, 13, 15, 17, 19, 21) * 2
        + (2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10)
        + (22, 25, 24, 23),
        strict=True,
    ),
)
_NIR_NO_MONTH = frozenset({0, *range(13, 20)})
_PPSN_LETTERS = "WABCDEFGHIJKLMNOPQRSTUV"
_HETU_CENTURIES = {"+": 1800, **dict.fromkeys("-YXWVU", 1900), **dict.fromkeys("ABCDEF", 2000)}
_HETU_CHECKS = string.digits + "".join(c for c in string.ascii_uppercase if c not in "GIOQZ")
_CF_DIGIT = "[0-9LMNPQRSTUV]"
_TFN_WEIGHTS = {9: (1, 4, 3, 7, 5, 8, 6, 9, 10), 8: (10, 7, 8, 4, 6, 3, 5, 1)}
_VERHOEFF_STEP = (1, 5, 7, 6, 2, 8, 3, 0, 9, 4)
_VERHOEFF_PRODUCT = [[_dihedral(j, k) for k in range(10)] for j in range(10)]
_VERHOEFF_PERMUTED = _permutations()
DE_CARD = r"[L-NPRTV-Y](?:[0-9]|[CF-HJ-NPRTV-Z]){8}"
IT_TAX_CODE = (
    f"[A-Z][A-Z]{{5}}{_CF_DIGIT}{{2}}[ABCDEHLMPRST]{_CF_DIGIT}{{2}}[A-Z]{_CF_DIGIT}{{3}}[A-Z]"
)
_DE_CARD_NAMES = _named(r"(?:personal)?ausweis(?:nummer|-?nr\.?)?")
_IT_CARD_NAMES = _named(r"carta[ _](?:d['\u2019]|di[ _])?identit[a\xe0]", "cie")

# Patterns open with a lone class (`\d\d{10}`, not `\d{11}`): sre skips to a first character only then.
IDENTIFIERS = (
    Identifier(
        "PESEL",
        "national_id_number",
        re.compile(r"\d\d{10}"),
        _pesel,
        _named("pesel"),
    ),
    Identifier(
        "birth number",
        "national_id_number",
        re.compile(r"\d\d{5}/?\d{4}"),
        _birth_number,
        _named(
            r"rodn[e\xe9a\xe1]\w* [c\u010d][i\xed]sl\w*",
            r"r\. ?[c\u010d]\.",
            r"r[c\u010d]",
            "birth number",
        ),
        re.compile(r"\d{6}/\d{4}"),
    ),
    Identifier("DNI", "national_id_number", re.compile(r"\d\d{7}-?[A-Z]"), _dni),
    Identifier("NIE", "national_id_number", re.compile(r"[XYZ]-?\d{7}-?[A-Z]"), _dni),
    Identifier(
        "NINO",
        "national_id_number",
        re.compile(
            f"{_letters_but('DFIQUV')}{_letters_but('DFIOQUV')}" r" ?\d{2} ?\d{2} ?\d{2} ?[A-D]",
        ),
        _nino,
        checked=False,
    ),
    Identifier(
        "codice fiscale",
        "tax_id",
        re.compile(IT_TAX_CODE),
        _codice_fiscale,
    ),
    Identifier(
        "NIR",
        "national_id_number",
        re.compile(r"[12] ?\d{2} ?\d{2} ?(?:\d{2}|2[AB]) ?\d{3} ?\d{3} ?\d{2}"),
        _nir,
        _named("nir", "insee", r"(?:num[e\xe9]ro de )?s[e\xe9]curit[e\xe9] sociale"),
        re.compile(r"[12] \d{2} \d{2} (?:\d{2}|2[AB]) \d{3} \d{3} \d{2}"),
    ),
    Identifier("PPSN", "national_id_number", re.compile(r"\d\d{6}[A-W][A-Z]?"), _ppsn),
    Identifier(
        "personnummer",
        "national_id_number",
        re.compile(r"\d\d(?:\d{2})?\d{4}[-+]?\d{4}"),
        _personnummer,
        _named("personnummer", "person-?nr", "pnr", "samordningsnummer"),
    ),
    Identifier(
        "HETU",
        "national_id_number",
        re.compile(r"\d\d{5}[-+A-FU-Y]\d{3}[0-9A-FHJ-NPR-Y]"),
        _hetu,
        _named("hetu", r"henkil[o\xf6]tunnus", "personbeteckning", "sotu"),
        re.compile(r"\d{6}(?:[+A-FU-Y]\d{3}[0-9A-Y]|-\d{3}[A-Y])"),
    ),
    Identifier(
        "fodselsnummer",
        "national_id_number",
        re.compile(r"\d\d{10}"),
        _fodselsnummer,
    ),
    Identifier(
        "CPR",
        "national_id_number",
        re.compile(r"\d\d{5}-?\d{4}"),
        _cpr,
        _named(r"cpr(?:-?n(?:umme)?r\.?)?", "personnummer"),
    ),
    Identifier(
        "CPF",
        "tax_id",
        re.compile(r"\d\d{2}\.?\d{3}\.?\d{3}-?\d{2}"),
        _cpf,
        _named("cpf"),
        re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}"),
    ),
    Identifier(
        "Aadhaar",
        "national_id_number",
        re.compile(r"[2-9]\d{3} ?\d{4} ?\d{4}"),
        _aadhaar,
        _named("aadhaa?r", "uidai", "uid"),
        re.compile(r"\d{4} \d{4} \d{4}"),
    ),
    Identifier("PAN", "tax_id", re.compile(r"[A-Z][A-Z]{4}\d{4}[A-Z]"), _pan, checked=False),
    Identifier(
        "SIN",
        "national_id_number",
        re.compile(r"\d\d{2}[ -]?\d{3}[ -]?\d{3}"),
        _sin,
        _named("sin", "social insurance number", r"num[e\xe9]ro d'assurance sociale", "nas"),
    ),
    Identifier(
        "TFN",
        "tax_id",
        re.compile(r"\d\d{2} ?\d{3} ?\d{2,3}"),
        _tfn,
        _named("tfn", "tax file number"),
    ),
    Identifier(
        "Steuer-ID",
        "tax_id",
        re.compile(r"[1-9]\d ?\d{3} ?\d{3} ?\d{3}"),
        _steuer_id,
        _named(r"steuer[- ]?id", r"(?:steuerliche )?(?:steuer)?identifikationsnummer", "idnr"),
    ),
    Identifier(
        "NIF",
        "tax_id",
        re.compile(r"[1235689]\d{8}"),
        _nif,
        _named("nif", "contribuinte"),
    ),
    Identifier(
        "BSN",
        "national_id_number",
        re.compile(r"\d\d{8}"),
        _bsn,
        _named("bsn", "burgerservicenummer", "sofinummer"),
    ),
    Identifier(
        "Personalausweis with check digit",
        "national_id_number",
        re.compile(rf"{DE_CARD}\d"),
        _icao,
        _DE_CARD_NAMES,
    ),
    Identifier(
        "Personalausweis",
        "national_id_number",
        re.compile(DE_CARD),
        _by_grammar,
        _DE_CARD_NAMES,
        checked=False,
    ),
    Identifier(
        "carta d'identita elettronica",
        "national_id_number",
        re.compile(r"[A-Z][A-Z]\d{5}[A-Z]{2}"),
        _by_grammar,
        _IT_CARD_NAMES,
        checked=False,
    ),
    Identifier(
        "carta d'identita cartacea",
        "national_id_number",
        re.compile(r"[A-Z][A-Z] ?\d{7}"),
        _by_grammar,
        _IT_CARD_NAMES,
        checked=False,
    ),
    Identifier(
        "cartao de cidadao",
        "national_id_number",
        re.compile(r"\d\d{7} ?\d ?[A-Z0-9]{2}\d"),
        _cartao_cidadao,
        _named(r"cart[a\xe3]o[ _](?:de[ _])?cidad[a\xe3]o"),
    ),
)
