"""PIIMB's masking scores: the characters a scanner masked, those to mask and those in both."""

from __future__ import annotations

from collections.abc import Mapping, Sequence


Spans = Sequence[tuple[int, int]]


def masking_counts(
    expected: Sequence[Spans],
    masked: Sequence[Spans],
    texts: Sequence[str],
) -> dict[str, int]:
    """Count over `texts` the characters to mask, masked, masked rightly and in the texts.

    Spans are merged where they overlap or touch before they are counted, as PIIMB merges them.
    `support` is what was to be masked, `predicted` what was masked, `correct` what is in both and
    `text` every character of the texts.
    """

    support = predicted = correct = 0

    for wanted, found in zip(expected, masked, strict=True):
        to_mask, was_masked = _merged(wanted), _merged(found)
        support += _length(to_mask)
        predicted += _length(was_masked)
        correct += _shared(to_mask, was_masked)

    return {
        "support": support,
        "predicted": predicted,
        "correct": correct,
        "text": sum(map(len, texts)),
    }


def masking_scores(counts: Mapping[str, int]) -> dict[str, float]:
    """Return precision, recall, F1, F2 and FPR from `masking_counts`, as PIIMB does."""

    support, predicted, correct = counts["support"], counts["predicted"], counts["correct"]
    precision = correct / predicted if predicted else 0.0
    recall = correct / support if support else 0.0
    others = counts["text"] - support

    return {
        "precision": precision,
        "recall": recall,
        "f1": _f_beta(precision, recall, 1),
        "f2": _f_beta(precision, recall, 2),
        "fpr": (predicted - correct) / others if others > 0 else 0.0,
    }


def _merged(spans: Spans) -> list[tuple[int, int]]:
    merged: list[list[int]] = []

    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    return [(start, end) for start, end in merged]


def _length(spans: Spans) -> int:
    return sum(end - start for start, end in spans)


def _shared(first: Spans, second: Spans) -> int:
    total = left = right = 0

    while left < len(first) and right < len(second):
        total += max(
            0,
            min(first[left][1], second[right][1]) - max(first[left][0], second[right][0]),
        )

        if first[left][1] < second[right][1]:
            left += 1
        else:
            right += 1

    return total


def _f_beta(precision: float, recall: float, beta: int) -> float:
    if precision + recall == 0:
        return 0.0

    squared = beta**2

    return (1 + squared) * (precision * recall) / (squared * precision + recall)
