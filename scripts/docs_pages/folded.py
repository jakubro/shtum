"""A chart led into a page: image, the section's prose, and its figures' table folded beneath."""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple


CHART_FOLDER = "accuracy"
SUMMARY = "The figures the chart draws"


class Drawn(NamedTuple):
    """A chart's title, which is its image's alternative text, and the text of its SVG file."""

    title: str
    svg: str


def fold(
    charts: dict[str, str],
    name: str,
    drawn: Drawn,
    body: Sequence[str],
    intro: Sequence[str] = (),
) -> list[str]:
    """Return `drawn`'s image, `intro` and folded `body`; its SVG is added to `charts` by path."""

    path = f"{CHART_FOLDER}/{name}.svg"

    if path in charts:
        raise ValueError(f"two charts named {path!r}")

    charts[path] = drawn.svg

    return [
        f"![{drawn.title}]({path})",
        "",
        *([*intro, ""] if intro else []),
        "<details>",
        f"<summary>{SUMMARY}</summary>",
        "",
        *body,
        "",
        "</details>",
    ]
