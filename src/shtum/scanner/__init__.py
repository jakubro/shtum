"""Run detectors over values and fields: one set of findings per value, one verdict per field."""

from __future__ import annotations

import os
import warnings
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeGuard, overload

from ._adjudication import answered, chosen_pick, covering_signals, entities_of, stands
from ._assembly import assemble, builtin
from ._config import read
from ._contract import Detector, check_findings, check_signals, depths, refuse_misfits
from ._keyed import keyed
from ._overlaps import explained, merge
from ..classify import disputed, fuse
from ..classify.calibration import Calibration
from ..classify.weights import Weights
from ..detectors import (
    Adjudicator,
    Credentials,
    FieldDetector,
    Formats,
    Rules,
    ValueDetector,
)
from ..detectors._checks import checked
from ..detectors._decoding import DEPTH, encoded
from ..detectors._engines import Column
from ..detectors._special import marked
from ..detectors.packs import languages
from ..frames import frame_fields, frame_kind, scan_series
from ..taxonomy import Taxonomy
from ..types import Field, FieldVerdict, Finding, Signal


if TYPE_CHECKING:
    from narwhals.typing import IntoDataFrame, IntoSeries


__all__ = ["Scanner"]

_IN_ENGINE = (Credentials, Formats, Rules)


class Scanner:
    """Find sensitive data in values with a set of detectors.

    `detectors=None` runs the built-in set, reading field names, value words and address formats
    in the packs `language` names: a shipped language code, the path of a pack file, or a sequence
    of both, each pack read by a field-name detector of its own. A sequence of detectors replaces
    the set and leaves `language` unread, so adding a detector of your own is
    `Scanner([*Scanner().detectors, mine])`. Every entity a detector declares must be known to
    `taxonomy`, the default taxonomy unless one is passed. An `adjudicator` settles the fields
    `classify` cannot. Raises `TypeError` for an object that is not a detector, an adjudicator that
    is not one, or a `language` that is neither a code, a path nor a sequence of them, and
    `ValueError` for two detectors sharing a name, an unknown entity, an empty `language`, or a
    built-in set with no shipped pack for a code or a malformed pack file.
    """

    def __init__(
        self,
        detectors: Sequence[Detector] | None = None,
        *,
        taxonomy: Taxonomy | None = None,
        language: str | os.PathLike[str] | Sequence[str | os.PathLike[str]] = "en",
        adjudicator: Adjudicator | None = None,
    ) -> None:
        if adjudicator is not None and not isinstance(adjudicator, Adjudicator):
            raise TypeError(
                f"{adjudicator!r} is not an adjudicator: it needs name, limit and settle()",
            )

        packs = languages(language) if detectors is None else ()
        self._detectors = builtin(packs) if detectors is None else tuple(detectors)
        refuse_misfits(self._detectors)
        self._taxonomy = Taxonomy() if taxonomy is None else taxonomy
        self._depth = depths(self._detectors, self._taxonomy)
        self._value_detectors = tuple(d for d in self._detectors if isinstance(d, ValueDetector))
        self._field_detectors = tuple(d for d in self._detectors if isinstance(d, FieldDetector))
        self._calibration = Calibration.shipped()
        self._adjudicated = self._calibration.adjudication()
        self._weights = Weights.shipped()
        self._adjudicator = adjudicator

    @classmethod
    def from_config(cls, path: str | os.PathLike[str]) -> Scanner:
        """Build the scanner the `.shtum.toml` at `path` describes, with no trust check.

        Its `language`, `entities`, `detectors` and `adjudicator` apply, added to the built-in set;
        `threshold` and `allow` belong to the `shtum` command and are not read here. A
        `module:Class` it names is imported and called. Raises `FileNotFoundError` for a missing
        file, and one `ValueError` listing every problem, each naming the file and the key: what
        the file states, and what building finds - an import, a constructor's arguments, a missing
        extra or model, an entity a detector reports that nothing declares.
        """

        parts = assemble(*read(Path(path)))

        return cls(parts.detectors, taxonomy=parts.taxonomy, adjudicator=parts.adjudicator)

    @property
    def detectors(self) -> tuple[Detector, ...]:
        """The detectors this scanner runs, in the order it runs them."""

        return self._detectors

    def scan(self, text: str) -> list[Finding]:
        """Return every finding in one string; offsets count code points."""

        return self.scan_values([text])[0]

    @overload
    def scan_values(self, values: Sequence[object]) -> list[list[Finding]]: ...

    @overload
    def scan_values(self, values: IntoSeries) -> IntoDataFrame: ...

    def scan_values(self, values: Any) -> Any:
        """Return the findings in each value, one list per value, in input order.

        `None` holds nothing. `bytes` are decoded as UTF-8, an invalid sequence read as U+FFFD, and
        offsets count code points of the decoded text; any other value is scanned as `str(value)`.
        Each distinct text reaches each detector once. Where findings overlap, each code point goes
        to the entity with the longest chain of groups above it in the taxonomy, then the higher
        score, the lower entity id and the lower detector name; overlapping findings of one entity
        become one. A `secret` finding, random-looking text no more specific entity explains, is
        dropped wherever a finding of another entity overlaps it. A finding whose value is an
        address that is not globally routable, an email at a domain reserved for examples, a card
        number published for testing, or a key a vendor publishes as an example or marks as a test
        key keeps its place and names why in `special_use`, as does a GitHub, npm or PyPI token
        failing the checksum or structure its format defines; one passing it scores 0.95 or more.
        Every check runs offline. A name attached to a value - `key: value`, `key=value`, a quoted
        pair, an `INSERT` column list, a header line - is read as a field's name is, by the field
        detectors, the other names of its block as its siblings; its value is a finding of the
        entity the name gives, scored as a field of that name would be, when the value is plausible
        for that entity and is neither a reference such as `${X}` nor a placeholder such as
        `<your-token>`. A run of base64, standard or URL-safe, of percent-encoding or of hex that
        decodes to readable text is scanned again, five encodings deep at most; each finding inside
        spans the whole encoded run - for percent-encoding, the part encoding what it found - and
        names the encodings in `decoded`, never the decoded value, while decoded text holding
        nothing is dropped. A pandas, polars or pyarrow series, or any other narwhals reads,
        returns a frame of its own library instead, one row per finding: `value_index` (the row's
        position), entity, start, end, score, detector, special_use and decoded, the encodings
        joined by commas; this needs the `frames` extra.
        Their indexes, extension arrays, categoricals and list or tuple subclasses are
        sequences of values. Raises `TypeError` for a bare `str`, `bytes`, `bytearray` or
        `memoryview`, which is one value, for a dataframe and for any other object of those
        libraries, and `ImportError` naming the extra when a series arrives without it.
        """

        if isinstance(values, str | bytes | bytearray | memoryview):
            message = (
                "scan_values takes a sequence of values; a string or bytes object is one value, "
                "so pass it to scan()"
            )

            raise TypeError(message)

        kind = frame_kind(values)

        if kind in ("frame", "other"):
            message = f"scan_values takes values or a series, not a {type(values).__name__}"

            raise TypeError(message + ("; classify takes a frame" if kind == "frame" else ""))

        if kind == "series":
            return scan_series(values, self._scan)

        return self._scan(values, None)

    @overload
    def classify(self, fields: Sequence[Field]) -> list[FieldVerdict]: ...

    @overload
    def classify(
        self,
        fields: IntoDataFrame,
        *,
        prefix: tuple[str, ...] = (),
    ) -> list[FieldVerdict]: ...

    def classify(self, fields: Any, *, prefix: tuple[str, ...] = ()) -> list[FieldVerdict]:
        """Return one verdict per field, in input order, naming the entity it holds or None.

        Fields sharing a parent path are siblings, which field detectors read, and every distinct
        value is scanned once. A value entity's evidence is its best finding score times the share
        of the field's distinct values holding it; a credential's is the best score alone, so one
        leaked key is never averaged away. A candidate's fused score is the sum of its evidence,
        each piece weighed by the weight fitted for its kind - a name, a sibling, value words, a
        backing, the values, a lowering - for that entity, its top-level group or every field, as
        `shtum/classify/weights.toml` holds them; a signal for a group above the candidate counts
        toward it, and a signal a later field detector gives with the entity and detail of an
        earlier one's, such as a word two packs both read, counts once. When entities under one
        group together hold most distinct values and no entity or group directly under it holds
        four fifths of theirs, the group is a candidate too, holding as well the values a detector
        reports it for. Its values' evidence is the mean, over the field's distinct values, of the
        best score found under it in each, so weak values pull it down; a credential group's is
        again the best score alone. Such a group is dropped when the values give an entity under it
        evidence as strong as its own, any other group when an entity under it fuses as high. A
        field whose type hint or values are boolean holds only a category such as gender, education
        or ethnicity, as does one whose texts, blank ones left out, are drawn from one of
        `true`/`false`/`t`/`f` and `yes`/`no`/`y`/`n` in any case, `t`, `f` or `no` alone aside; a
        numeric, temporal or UUID field holds only what such a type can carry, and an integer one of
        20 distinct values or fewer a category too. Each candidate's score is then the precision
        measured for its fused score on the evaluation's training data, as `docs/ACCURACY.md`
        reports. The verdict is the highest score of at least 0.5, ties going to the more specific
        entity, except that a rolled-up group scoring at least 0.5 takes the place of the entity
        under it, while an entity the field's name names that holds most of a rolled-up group's
        values stays above that group; `alternates` lists the other candidates, highest first, and
        `support` each piece of evidence behind the verdict with its contribution, the
        contributions summing to the fused score. `leaks` lists each entity found in the field's
        values that the verdict neither names nor sits above, however few values hold it, with how
        many distinct values do and its best score; a field without an entity lists every one its
        type permits. A support entry or leak whose every value holds the entity in special-use
        findings only is marked so. With an `adjudicator`, each field whose evidence points two ways
        - its name and its values naming unrelated entities, or two unrelated candidates scoring
        within 0.1 of each other - is put to it with the nearest group above both, in input order
        and up to its `limit` per call. A pick naming the verdict's own entity leaves the verdict as
        it is. Any other pick adds 0.7 to that candidate's fused score, never to an entity under it,
        counts as named by the field's name, is never dropped for an entity under it, and lowers
        every entity under it by half; the field is fused again and scored on the curves fitted for
        such verdicts, and when that leaves the field without an entity, the deterministic verdict
        stands. It stands too when the pick is a group covering another of the field's candidates,
        signals or findings and fusing again ends on an entity neither offered nor the deterministic
        one. Every answer joins the verdict's support as `<name>:<pick>`, a `none` answer as
        `<name>:none`. An adjudicator that cannot be reached leaves the remaining verdicts as they
        are and raises one `RuntimeWarning` naming the cause. No input value appears in a verdict. A
        dataframe gives one field per column, its path `prefix` plus the column's name, its type
        hint the column's narwhals dtype; this needs the `frames` extra. Raises `TypeError` for a
        lone `Field`, an item that is not one, a series, a lazy frame or any other object of a
        dataframe library but a list or tuple, or a `prefix` beside fields, which carry their own
        paths; `ValueError` for an empty path or an adjudicator's pick that is not a candidate; and
        `ImportError` naming the extra when a dataframe arrives without it.
        """

        if isinstance(fields, Field | str | bytes):
            message = "classify takes a sequence of fields; wrap a single Field in a list"

            raise TypeError(message)

        kind = frame_kind(fields)

        if kind in ("series", "other"):
            message = f"classify takes a frame or fields, not a {type(fields).__name__}"

            raise TypeError(message + ("; scan_values takes a series" if kind == "series" else ""))

        engine = None

        if kind == "frame":
            fields, engine = frame_fields(fields, prefix)
        elif prefix:
            message = "prefix names a dataframe's columns; a field carries its own path"

            raise TypeError(message)

        fields = list(fields)

        for index, item in enumerate(fields):
            if not isinstance(item, Field):
                message = f"item {index} is {type(item).__name__}, not a Field"

                raise TypeError(message)

            if not item.path:
                message = f"field {index} has an empty path; its last segment is the field's name"

                raise ValueError(message)

        texts = [[_text(value) for value in item.values] for item in fields]
        merged = self._merged([text for field_texts in texts for text in field_texts], engine)
        parents: dict[tuple[str, ...], list[int]] = {}

        for index, item in enumerate(fields):
            parents.setdefault(item.path[:-1], []).append(index)

        verdicts = []
        adjudicator = self._adjudicator
        left = None if adjudicator is None else adjudicator.limit

        for index, item in enumerate(fields):
            siblings = [fields[other] for other in parents[item.path[:-1]] if other != index]
            distinct = dict.fromkeys(text for text in texts[index] if text is not None)
            findings = {text: merged[text] for text in distinct}
            signals = self._assess(item, siblings)
            verdict = fuse(
                item,
                signals,
                findings,
                self._taxonomy,
                self._depth,
                self._calibration,
                weights=self._weights,
            )
            candidates = (
                disputed(verdict, signals, findings, self._taxonomy)
                if adjudicator is not None and left != 0
                else ()
            )

            if adjudicator is not None and candidates:
                left = None if left is None else left - 1

                try:
                    chosen = adjudicator.settle(item, siblings, candidates)
                except OSError as error:
                    left = 0
                    message = (
                        f"adjudicator {adjudicator.name!r} could not be reached, so the remaining "
                        f"verdicts are the deterministic ones: {error}"
                    )
                    warnings.warn(message, RuntimeWarning, stacklevel=2)
                else:
                    pick = chosen_pick(adjudicator.name, chosen, candidates)

                    if pick is not None and pick != verdict.entity:
                        covered = covering_signals(
                            adjudicator.name,
                            pick,
                            entities_of(candidates, signals, findings),
                            self._taxonomy,
                        )
                        again = fuse(
                            item,
                            [*signals, *covered],
                            findings,
                            self._taxonomy,
                            self._depth,
                            self._adjudicated,
                            picked=pick,
                            weights=self._weights,
                        )
                        verdict = again if stands(again, verdict, candidates, covered) else verdict

                    if chosen is not None:
                        verdict = answered(verdict, adjudicator.name, chosen)

            verdicts.append(verdict)

        return verdicts

    def _scan(self, values: Sequence[object], engine: str | None) -> list[list[Finding]]:
        texts = [_text(value) for value in values]
        merged = self._merged(texts, engine)

        return [[] if text is None else list(merged[text]) for text in texts]

    def _merged(self, texts: Sequence[str | None], engine: str | None) -> dict[str, list[Finding]]:
        distinct = tuple(dict.fromkeys(text for text in texts if text is not None))

        return {
            text: self._resolved(text, found, 0)
            for text, found in zip(distinct, self._detect(distinct, engine), strict=True)
        }

    def _resolved(self, text: str, found: Sequence[Finding], depth: int) -> list[Finding]:
        plain = [
            *found,
            *(
                keyed(
                    text,
                    found,
                    self._assess,
                    self._taxonomy,
                    self._depth,
                    self._calibration,
                    self._weights,
                )
                if self._field_detectors
                else ()
            ),
        ]
        decoded = [
            f
            for f in self._decoded(text, depth)
            if not any(
                p.start < f.end
                and f.start < p.end
                and (p.entity == f.entity or f.entity in self._taxonomy.ancestors(p.entity))
                for p in plain
            )
        ]
        kept = explained([*plain, *decoded])
        own = [f for f in kept if not f.decoded]
        resolved = [
            marked(checked(f, text, self._taxonomy), text, self._taxonomy)
            for f in merge(own, self._depth)
        ]

        return sorted([*resolved, *(f for f in kept if f.decoded)], key=lambda f: (f.start, f.end))

    def _decoded(self, text: str, depth: int) -> list[Finding]:
        if depth >= DEPTH:
            return []

        best: dict[tuple[str, int, int], Finding] = {}

        for run in encoded(text):
            inner = self._resolved(run.decoded, self._detect((run.decoded,), None)[0], depth + 1)

            for f in inner:
                start, end = (
                    (run.start + run.offsets[f.start], run.start + run.offsets[f.end])
                    if run.offsets
                    else (run.start, run.end)
                )
                mapped = replace(f, start=start, end=end, decoded=(run.encoding, *f.decoded))
                key = (f.entity, start, end)

                if key not in best or _outranks(mapped, best[key]):
                    best[key] = mapped

        return list(best.values())

    def _assess(self, item: Field, siblings: Sequence[Field]) -> list[Signal]:
        signals: list[Signal] = []
        read: set[tuple[str, str]] = set()

        for detector in self._field_detectors:
            try:
                found = detector.assess(item, siblings)
            except Exception as error:
                error.add_note(f"raised by detector {detector.name!r}")

                raise

            check_signals(detector, found)
            signals += [s for s in found if (s.entity, s.detail) not in read] if read else found
            read |= {(s.entity, s.detail) for s in found}

        return signals

    def _detect(self, texts: tuple[str, ...], engine: str | None) -> list[list[Finding]]:
        if not texts:
            return []

        collected: list[list[Finding]] = [[] for _ in texts]
        column = (
            _column(texts, engine)
            if engine is not None and any(map(_in_engine, self._value_detectors))
            else None
        )

        for detector in self._value_detectors:
            try:
                if column is not None and _in_engine(detector):
                    results = detector._detect_in(column)
                else:
                    results = detector.detect(texts)
            except Exception as error:
                error.add_note(f"raised by detector {detector.name!r}")

                raise

            check_findings(detector, texts, results)

            for found, findings in zip(collected, results, strict=True):
                found.extend(findings)

        return collected


def _column(texts: tuple[str, ...], engine: str) -> Column | None:
    try:
        return Column(texts, engine)
    except UnicodeEncodeError:
        # A lone surrogate is valid in a str and in no engine's UTF-8 strings.
        return None


def _in_engine(detector: ValueDetector) -> TypeGuard[Credentials | Formats | Rules]:
    return type(detector) in _IN_ENGINE


def _outranks(finding: Finding, held: Finding) -> bool:
    return (finding.special_use is None, finding.score) > (held.special_use is None, held.score)


def _text(value: object) -> str | None:
    if value is None or isinstance(value, str):
        return value

    if isinstance(value, bytes | bytearray | memoryview):
        return bytes(value).decode(errors="replace")

    return str(value)
