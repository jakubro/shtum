"""The results detectors produce and consumers read, and the field a caller asks about."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    """A sensitive span in one string; `start` and `end` count code points, `score` runs 0 to 1.

    `special_use` says why the value is reserved by a standard or published for testing, such as
    `loopback address` or `test card`; it is None for any other value. `decoded` names the
    encodings the finding was found under, outermost first, such as `("base64",)`; it is empty for
    a finding in the text as given.
    """

    entity: str
    start: int
    end: int
    score: float
    detector: str
    special_use: str | None = None
    decoded: tuple[str, ...] = ()


@dataclass(frozen=True)
class Field:
    """A named field of structured data; the last `path` segment is its name, the rest context."""

    path: tuple[str, ...]
    values: Sequence[object] = ()
    type_hint: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class Support:
    """One piece of a verdict's evidence and what it contributed to the score before calibration.

    A value detector's piece gives the share and count of distinct values it matched, `special_use`
    true when every one holds the entity in special-use findings only; a field detector's signal
    gives its `detail`, such as `email token` or `sibling: email_address`. The
    contributions of a verdict's support sum to its score before calibration.
    """

    detector: str
    share: float | None
    distinct: int | None
    special_use: bool = False
    contribution: float = 0.0
    detail: str | None = None


@dataclass(frozen=True)
class Leak:
    """An entity in some of a field's values that its verdict does not cover - never a value.

    `distinct` counts the field's distinct values holding it, and `score` is its best finding's
    that is not special-use, or its best finding's when all are; `special_use` is true when every
    one of those values holds it in special-use findings only.
    """

    entity: str
    distinct: int
    score: float
    special_use: bool = False


@dataclass(frozen=True)
class FieldVerdict:
    """One field's entity, its score, the runners-up, the evidence behind it and what leaked in.

    `leaks` lists each entity the field's values hold that the verdict neither names nor sits above;
    no value appears anywhere in a verdict.
    """

    path: tuple[str, ...]
    entity: str | None
    score: float
    alternates: tuple[tuple[str, float], ...]
    support: tuple[Support, ...]
    leaks: tuple[Leak, ...] = ()


@dataclass(frozen=True)
class Signal:
    """What a field detector concludes about a whole field; `score` below zero argues against it."""

    entity: str
    score: float
    detector: str
    detail: str
