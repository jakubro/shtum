"""The charts leading `docs/ACCURACY.md`'s head-to-head and PIIMB sections, from their figures."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .chart import Marker, Series
from .count_chart import Row as CountRow
from .count_chart import bars
from .figure import Key
from .folded import Drawn
from .forest_chart import INTERVAL, NEUTRAL, Cell, Panel, Row, forest
from .plane_chart import Link, Mark, Merge, Range, counted, plane


Counts = Mapping[str, int]
Rows = Sequence[tuple[str, Counts]]
Tests = Sequence[Mapping[str, Any]]
SHTUM = "shtum"
NER = "shtum, NER extra"
BOTH = "shtum, with and without the NER extra"
OTHERS: tuple[tuple[int, Marker], ...] = ((2, "square"), (3, "diamond"), (0, "circle"))
GROUPS: dict[str, tuple[int, Marker]] = {
    "English tasks": (1, "circle"),
    "multilingual": (2, "square"),
    "mapa": (3, "diamond"),
    "average": (0, "diamond"),
}
CHARACTERS = Series("characters", 1, "square", "solid")
TO_MASK = Series("characters to mask", 2, "circle", "solid")
FOUND = Series("Secret lines found", 2, "square", "solid")
FLAGGED = Series("Look-alike lines flagged", 1, "circle", "solid")
ENGLISH_AVERAGE = "English average"


def field_set(name: str, rows: Rows, tests: Tests = ()) -> Drawn:
    """Return each tool's precision and recall on a field set, with 95% Wilson intervals both ways.

    A tool's name ends in an asterisk where `tests` hold a supported difference from shtum.
    """

    title = f"Precision and recall of each tool on {name}"
    styles = _styles([label for label, _ in rows])
    labels = {label: _starred(label, tests, "right") for label, _ in rows}
    marks = [
        _tested(
            counted(
                labels[label],
                Cell(c["correct"], c["predicted"]),
                Cell(c["correct"], c["support"]),
                styles[label][0],
                hollow=styles[label][1],
                intervals=True,
            ),
            _against(label, tests, "right"),
        )
        for label, c in rows
    ]

    merges = [Merge(labels[SHTUM], labels[NER], BOTH)] if {SHTUM, NER} <= labels.keys() else []

    return Drawn(title, plane(title, marks, 1, merges=merges))


def credentials(rows: Rows, tests: Tests = ()) -> Drawn:
    """Return each tool's precision and recall on CredData, with 95% Wilson intervals both ways."""

    return field_set("CredData", rows, tests)


def tab(rows: Rows, tests: Tests = ()) -> Drawn:
    """Return each tool's person-name precision and recall on TAB, exact joined to overlap.

    A tested tool's overlap mark carries its own label, so each rule's asterisk is drawn where
    `tests` support it.
    """

    title = "Exact and overlap precision and recall of each tool on TAB"
    styles = _styles([label for label, _ in rows])
    marks: list[Mark] = []
    links = []

    for label, c in rows:
        series, _ = styles[label]
        exact = _starred(label, tests, "exact")
        overlap = _starred(f"{label}, overlap", tests, "overlap", label)
        marks += [
            _tested(
                counted(
                    exact,
                    Cell(c["exact"], c["predicted"]),
                    Cell(c["exact"], c["support"]),
                    series,
                    intervals=True,
                ),
                _against(label, tests, "exact"),
            ),
            _tested(
                counted(
                    overlap,
                    Cell(c["overlap"], c["predicted"]),
                    Cell(c["overlap"], c["support"]),
                    series,
                    hollow=True,
                    labelled=_test(label, tests, "overlap") is not None,
                    intervals=True,
                ),
                _against(label, tests, "overlap"),
            ),
        ]
        links.append(Link(exact, overlap))

    keys = [
        *(Key(label, "dot", styles[label][0]) for label, _ in rows),
        Key("exact", "dot", NEUTRAL),
        Key("overlap", "dot", NEUTRAL, hollow=True),
        Key(INTERVAL, "line", NEUTRAL),
    ]

    return Drawn(title, plane(title, marks, 1, links=links, keys=keys))


def bench(rows: Rows, tests: Tests = ()) -> Drawn:
    """Return each tool's recall of secret lines and its share of look-alike lines flagged."""

    title = "Recall and false flags of each tool on the secrets bench"
    forest_rows = [
        Row(
            _starred(label, tests, "right"),
            (Cell(c["found"], c["support"]), Cell(c["flagged"], c["alike"])),
        )
        for label, c in rows
    ]
    panels = (
        Panel("Secret lines found", FOUND, "none labelled"),
        Panel("Look-alike lines flagged", FLAGGED, "none"),
    )

    return Drawn(title, forest(title, forest_rows, panels, unit="tools"))


def tasks(held: Sequence[tuple[str, Mapping[str, Any]]]) -> Drawn:
    """Return each PIIMB task's characters and those to mask, as `(name, task)`, on a log axis."""

    title = "Characters and characters to mask in each PIIMB task"
    rows = [CountRow(name, (task["characters"], task["support"])) for name, task in held]

    return Drawn(title, bars(title, rows, (CHARACTERS, TO_MASK), "Characters (log scale)"))


def scores(
    title: str,
    held: Sequence[tuple[str, str, Mapping[str, float]]],
    before: Sequence[tuple[str, str, Mapping[str, float]]] = (),
    intervals: Mapping[str, Mapping[str, Sequence[float]]] | None = None,
) -> Drawn:
    """Return tasks' precision and recall with equal-F2 curves, joined to `before`'s if given.

    Both are `(name, group, scores)`, the group being a key of `GROUPS`. `intervals` holds, by task
    name, each metric's bootstrap interval and draws a whisker through the task's mark.
    """

    marks = [
        _task(name, group, task, hollow=False, labelled=True, ranges=(intervals or {}).get(name))
        for name, group, task in held
    ]
    links = []

    for name, group, task in before:
        marks.append(_task(f"{name}, default install", group, task, hollow=True, labelled=False))
        links.append(Link(f"{name}, default install", name))

    keys = [Key(_series(group).name, "dot", _series(group)) for group in _groups(held)]

    if before:
        keys.append(Key("hollow: default install", "dot", NEUTRAL, hollow=True))

    if intervals:
        keys.append(Key("95% bootstrap interval", "line", NEUTRAL))

    return Drawn(title, plane(title, marks, 2, links=links, keys=keys))


def _task(
    name: str,
    group: str,
    task: Mapping[str, float],
    *,
    hollow: bool,
    labelled: bool,
    ranges: Mapping[str, Sequence[float]] | None = None,
) -> Mark:
    tip = f"{name}: precision {task['precision']:.3f}, recall {task['recall']:.3f}, F2 {task['f2']:.3f}"

    return Mark(
        name,
        task["precision"],
        task["recall"],
        _series(group),
        tip,
        hollow,
        labelled=labelled,
        precision_range=Range(*ranges["precision"]) if ranges else None,
        recall_range=Range(*ranges["recall"]) if ranges else None,
    )


def _series(group: str) -> Series:
    slot, marker = GROUPS[group]
    names = {
        "multilingual": "multilingual task",
        "mapa": "MAPA English documents",
        "average": ENGLISH_AVERAGE,
    }

    return Series(names.get(group, group), slot, marker, "solid")


def _groups(held: Sequence[tuple[str, str, Mapping[str, float]]]) -> list[str]:
    return list(dict.fromkeys(group for _, group, _ in held))


def _styles(labels: Sequence[str]) -> dict[str, tuple[Series, bool]]:
    styles = {}
    others = 0

    for label in labels:
        if label in (SHTUM, NER):
            styles[label] = (Series(label, 1, "circle", "solid"), label == NER)
        else:
            slot, marker = OTHERS[others % len(OTHERS)]
            styles[label] = (Series(label, slot, marker, "solid"), False)
            others += 1

    return styles


def p_value(value: float) -> str:
    """Return a p-value to three decimals, or in scientific form where it is under a thousandth."""

    if value == 0:
        return "< 1e-300"

    return f"{value:.3f}" if value >= 0.001 else f"{value:.2e}"


def _test(label: str, tests: Tests, measure: str) -> Mapping[str, Any] | None:
    return next((t for t in tests if t["scanner"] == label and t["measure"] == measure), None)


def _starred(label: str, tests: Tests, measure: str, scanner: str | None = None) -> str:
    test = _test(scanner or label, tests, measure)

    return f"{label} *" if test and test["supported"] else label


def _against(label: str, tests: Tests, measure: str) -> str:
    test = _test(label, tests, measure)

    if test is None:
        return ""

    return (
        f"; against shtum on {test['items']} items it is right alone on {test['other_only']} and shtum on "
        f"{test['shtum_only']}, adjusted p {p_value(test['adjusted_p'])}"
    )


def _tested(mark: Mark, against: str) -> Mark:
    return mark._replace(tip=mark.tip + against)
