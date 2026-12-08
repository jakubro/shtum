"""Wilson intervals of a few counts, as the accuracy page reports them."""

from __future__ import annotations

from scripts.accuracy_report.precision import wilson
from .tables import table


COUNTS = ((2, 2), (20, 20), (200, 200), (18, 20), (180, 200), (900, 1000))


def intervals() -> str:
    """Return the 95% Wilson interval of each of `COUNTS`, as the accuracy page writes one."""

    rows = []

    for correct, total in COUNTS:
        low, high = wilson(correct, total)
        rows.append((str(correct), str(total), f"{correct / total:.3f} ({low:.2f}-{high:.2f})"))

    return table(["Correct", "Predicted", "Precision, with its interval"], rows)
