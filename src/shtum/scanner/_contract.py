"""What the scanner holds detectors to: distinct names, declared entities, well-formed results."""

from __future__ import annotations

from collections.abc import Sequence

from ..detectors import FieldDetector, ValueDetector
from ..taxonomy import Taxonomy
from ..types import Finding, Signal


__all__ = ["Detector", "check_findings", "check_signals", "depths", "refuse_misfits"]

Detector = ValueDetector | FieldDetector


def refuse_misfits(detectors: Sequence[object]) -> None:
    """Raise for an object that is not a detector, or for two detectors sharing a name."""

    names: set[str] = set()

    for detector in detectors:
        if not isinstance(detector, ValueDetector | FieldDetector):
            message = (
                f"{detector!r} is not a detector: it needs name, entities, and detect() or assess()"
            )

            raise TypeError(message)

        if detector.name in names:
            message = f"two detectors are named {detector.name!r}; each needs its own name"

            raise ValueError(message)

        names.add(detector.name)


def depths(detectors: Sequence[Detector], taxonomy: Taxonomy) -> dict[str, int]:
    """Return each declared entity's longest chain of groups; raise for one the taxonomy lacks."""

    depth: dict[str, int] = {}

    for detector in detectors:
        for entity in detector.entities:
            try:
                _chain(taxonomy, entity, depth)
            except KeyError as error:
                message = (
                    f"detector {detector.name!r} declares {entity!r}, which the taxonomy does not "
                    "hold; extend the taxonomy and pass it as taxonomy="
                )

                raise ValueError(message) from error

    return depth


def check_findings(detector: ValueDetector, texts: Sequence[str], results: object) -> None:
    """Raise unless `results` holds, per text, findings with valid spans, scores and entities."""

    if not isinstance(results, list | tuple):
        message = (
            f"detector {detector.name!r} returned {type(results).__name__}; "
            "detect returns one list per text"
        )

        raise TypeError(message)

    if len(results) != len(texts):
        message = (
            f"detector {detector.name!r} returned {len(results)} results for {len(texts)} texts; "
            "detect returns one list per text"
        )

        raise ValueError(message)

    for text, findings in zip(texts, results, strict=True):
        if not isinstance(findings, list | tuple):
            message = (
                f"detector {detector.name!r} returned {type(findings).__name__} for a text; "
                "detect returns a list of findings per text"
            )

            raise TypeError(message)

        for finding in findings:
            if not isinstance(finding, Finding):
                message = f"detector {detector.name!r} reported {finding!r}, which is not a Finding"

                raise TypeError(message)

            if not 0 <= finding.start < finding.end <= len(text):
                message = (
                    f"detector {detector.name!r} reported span {finding.start}-{finding.end} "
                    f"in a text of {len(text)} code points"
                )

                raise ValueError(message)

            if not 0 <= finding.score <= 1:
                message = (
                    f"detector {detector.name!r} reported score {finding.score!r}; scores run "
                    "from 0 to 1"
                )

                raise ValueError(message)

            if finding.entity not in detector.entities:
                message = (
                    f"detector {detector.name!r} reported {finding.entity!r}, which its entities "
                    "do not declare"
                )

                raise ValueError(message)


def check_signals(detector: FieldDetector, signals: object) -> None:
    """Raise unless `signals` is a list of signals with valid scores and entities."""

    if not isinstance(signals, list | tuple):
        message = (
            f"detector {detector.name!r} returned {type(signals).__name__}; "
            "assess returns a list of signals"
        )

        raise TypeError(message)

    for signal in signals:
        if not isinstance(signal, Signal):
            message = f"detector {detector.name!r} reported {signal!r}, which is not a Signal"

            raise TypeError(message)

        if not -1 <= signal.score <= 1:
            message = (
                f"detector {detector.name!r} reported score {signal.score!r}; signal scores run "
                "from -1 to 1"
            )

            raise ValueError(message)

        if signal.entity not in detector.entities:
            message = (
                f"detector {detector.name!r} signalled {signal.entity!r}, which its entities "
                "do not declare"
            )

            raise ValueError(message)


def _chain(taxonomy: Taxonomy, entity: str, known: dict[str, int]) -> int:
    # The deepest ancestor is a parent, so walking ancestors works; len() overranks two parents.
    if entity not in known:
        known[entity] = max(
            (_chain(taxonomy, group, known) + 1 for group in taxonomy.ancestors(entity)),
            default=0,
        )

    return known[entity]
