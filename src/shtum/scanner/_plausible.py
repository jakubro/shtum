"""Whether a value could hold an entity: what is no value at all, and the entity's written shape."""

from __future__ import annotations

import re

from ..taxonomy import Taxonomy


__all__ = ["plausible"]

_REFERENCE_RE = re.compile(r"\$\{|\$\(|\{\{|\{%|^\$[A-Za-z_]\w*$|^%[A-Za-z_]\w*%$|^<[^<>]*>$")
_PLACEHOLDER_RE = re.compile(
    r"(?i)^(?:change[_ -]?me|replace[_ -]?me|todo|tbd|fixme|placeholder|redacted|masked|hidden|"
    r"dummy|example|sample|secret|password|your[\w -]*|[\w -]*[_ -]here|\.\.\.|n/?a|-+)$",
)
_CODE_RE = re.compile(r"^[A-Za-z_][\w.]*\s*(?:\(.*\)|\[.*\])$")
_EMPTY = frozenset(
    {"", "null", "none", "nil", "undefined", "true", "false", "yes", "no", "on", "off"},
)
_CREDENTIAL = "credential"
_COMMENT_RE = re.compile(r"^(?:#|//|/\*|<!--)")
_EXPRESSION_RE = re.compile(
    r"\|\||&&|=>|\btypeof\b|\bfunction\b|\bnew\s|^[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)+$"
    r"|^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$|^&?[a-z][a-z0-9]*(?:_[a-z0-9]+)+$|^[a-z]+(?:[A-Z][a-z]+)+$",
)
_PATH_RE = re.compile(r"^(?:/|\./|\.\./|~/|[A-Za-z]:\\)")
_TYPES = frozenset(
    {
        "string", "str", "text", "int", "integer", "number", "bool", "boolean", "any", "object",
        "function", "hash", "value", "pass", "pwd", "key", "token", "secret", "password",
    },
)  # fmt: skip
_TEST_WORDS_RE = re.compile(
    r"(?i)test|example|sample|dummy|fake|mock|placeholder|lorem|changeme|xxxx|\*\*\*|my[_-]|your|"
    r"^(?:foo|bar|baz)|token|secret|passw|api[_-]?key|\.\.\.|\(\)|\)\.|^[)(:@]|^0x[0-9a-f]+$|^\d+\.\d+$",
)
_KEY_MATERIAL = 40
_ANYTHING_MAX = 120
_PERSON_WORDS_MAX = 5
_PERSON_MAX = 60
_DATE_MAX = 40
_AGE_MAX = 130
_HANDLE_MAX = 64
_PASSPHRASE_MIN = 4
_PASSPHRASE_MAX = 256
_PIN_MIN = 4
_PIN_MAX = 8
_SECRET_MIN = 8
_SECRET_MAX = 4096
_NUMBERED_MIN = 4
_NUMBERED_MAX = 40
_NUMBERED_DIGITS = 4
_POSTAL_CODE_MIN = 3
_POSTAL_CODE_MAX = 12
_POSTAL_CODE_DIGITS = 2
_ADDRESS_MIN = 5
_ADDRESS_MAX = 200
_ADDRESS_WORDS = 2
_PHONE_DIGITS = 7
_WORD_MAX = 40
_TEXT_MAX = 200
_YEAR_RE = re.compile(r"(?<!\d)(?:1[89]|20)\d{2}(?!\d)")
_DATE_RE = re.compile(r"(?<!\d)\d{1,4}[-/. ]\d{1,2}[-/. ]\d{1,4}(?!\d)")
_DIGITS_RE = re.compile(r"\d")
_WORD_START_RE = re.compile(r"(?:^|[\s'-])[^\W\d_]")


def plausible(entity: str, value: str, taxonomy: Taxonomy, key: str = "") -> bool:
    """Whether `value`, named `key`, could hold `entity`.

    It is none of a reference, a placeholder, an empty word, a call or subscript, or one repeated
    character, and is shaped as the entity or the nearest group above it with a shape is written;
    for a credential it is neither code, a comment, a path, a test value nor the name of a variable.
    """

    text = value.strip()

    if _CREDENTIAL in (entity, *taxonomy.ancestors(entity)) and _not_secret(text, key):
        return False

    if (
        text.casefold() in _EMPTY
        or _REFERENCE_RE.search(text)
        or _PLACEHOLDER_RE.match(text)
        or _CODE_RE.match(text)
    ):
        return False

    if len(set(text.casefold())) == 1 and len(text) > 1:
        return False

    shape = next(
        (
            shape
            for key in (entity, *taxonomy.ancestors(entity))
            for shaped, shape in _SHAPES
            if shaped == key
        ),
        _anything,
    )

    return shape(text)


def _not_secret(text: str, key: str) -> bool:
    folded = re.sub(r"[\W_]+", "", text).casefold()

    return bool(
        _COMMENT_RE.match(text)
        or _EXPRESSION_RE.search(text)
        or _PATH_RE.match(text)
        or _TEST_WORDS_RE.search(text)
        or text.casefold() in _TYPES
        or (any(c.isalpha() for c in text) and not any(c.isascii() and c.isalpha() for c in text))
        or (folded and folded == re.sub(r"[\W_]+", "", key).casefold()),
    )


def _anything(text: str) -> bool:
    return 0 < len(text) <= _ANYTHING_MAX


def _person(text: str) -> bool:
    words = text.split()

    return (
        0 < len(words) <= _PERSON_WORDS_MAX
        and len(text) <= _PERSON_MAX
        and not _DIGITS_RE.search(text)
        and all(any(c.isalpha() for c in word) for word in words)
        and any(word[:1].isupper() for word in words)
        and all(c.isalpha() or c in " .'-\u2019" for c in text)
    )


def _date(text: str) -> bool:
    return len(text) <= _DATE_MAX and bool(_DATE_RE.search(text) or _YEAR_RE.search(text))


def _age(text: str) -> bool:
    number = text.split(maxsplit=1)[0] if text.split() else ""

    return number.isdigit() and int(number) <= _AGE_MAX


def _handle(text: str) -> bool:
    return (
        0 < len(text) <= _HANDLE_MAX
        and not any(c.isspace() for c in text)
        and any(c.isalpha() for c in text)
    )


def _passphrase(text: str) -> bool:
    return _PASSPHRASE_MIN <= len(text) <= _PASSPHRASE_MAX


def _pin(text: str) -> bool:
    return text.isdigit() and _PIN_MIN <= len(text) <= _PIN_MAX


def _secret(text: str) -> bool:
    return _SECRET_MIN <= len(text) <= _SECRET_MAX and not any(c.isspace() for c in text)


def _key(text: str) -> bool:
    return "-----BEGIN" in text or (len(text) >= _KEY_MATERIAL and _secret(text))


def _numbered(text: str) -> bool:
    return (
        _NUMBERED_MIN <= len(text) <= _NUMBERED_MAX
        and len(_DIGITS_RE.findall(text)) >= _NUMBERED_DIGITS
    )


def _postal_code(text: str) -> bool:
    return (
        _POSTAL_CODE_MIN <= len(text) <= _POSTAL_CODE_MAX
        and len(_DIGITS_RE.findall(text)) >= _POSTAL_CODE_DIGITS
    )


def _address(text: str) -> bool:
    return (
        _ADDRESS_MIN <= len(text) <= _ADDRESS_MAX
        and bool(_DIGITS_RE.search(text))
        and len(text.split()) >= _ADDRESS_WORDS
    )


def _phone(text: str) -> bool:
    return len(_DIGITS_RE.findall(text)) >= _PHONE_DIGITS and all(
        c.isdigit() or c in " +-().x/" for c in text
    )


def _email(text: str) -> bool:
    return "@" in text and not any(c.isspace() for c in text)


def _word(text: str) -> bool:
    return 0 < len(text) <= _WORD_MAX and bool(_WORD_START_RE.search(text))


def _text(text: str) -> bool:
    return 0 < len(text) <= _TEXT_MAX and bool(_WORD_START_RE.search(text))


_SHAPES = (
    ("person_name", _person),
    ("date_of_birth", _date),
    ("age", _age),
    ("username", _handle),
    ("online_identifier", _handle),
    ("email_address", _email),
    ("phone_number", _phone),
    ("postal_address", _address),
    ("postal_code", _postal_code),
    ("government_id", _numbered),
    ("payment_card_number", _numbered),
    ("bank_account_number", _numbered),
    ("pin", _pin),
    ("password", _passphrase),
    ("private_key", _key),
    ("credential", _secret),
    ("gender", _word),
    ("nationality", _word),
    ("special_category", _text),
    ("employee_number", _anything),
    ("employment", _text),
    ("education_level", _text),
)
