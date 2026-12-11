"""The pages check fails on a chart its builder would draw differently and on one no page shows."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import pages


DRAWN = "<svg>drawn</svg>\n"


@pytest.mark.parametrize(
    ("page", "chart", "failed"),
    [
        ("![chart](chart.svg)\n", DRAWN, False),
        ("![chart](chart.svg)\n", "<svg>edited</svg>\n", True),
        ("no image here\n", DRAWN, True),
    ],
)
def test_check_holds_a_chart_to_its_builder_and_to_a_page(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    page: str,
    chart: str,
    failed: bool,
) -> None:
    (tmp_path / "page.md").write_text(page, encoding="utf-8")
    (tmp_path / "chart.svg").write_text(chart, encoding="utf-8")
    monkeypatch.setattr(pages, "DOCS", tmp_path)
    monkeypatch.setattr(pages, "PAGES", {})
    monkeypatch.setattr(pages, "CHARTS", {"chart.svg": lambda: DRAWN})

    assert (pages.check() == 1) is failed
    assert ("chart.svg" in capsys.readouterr().err) is failed
