"""A rule's filter program reads its match's context and decides as the language says."""

from __future__ import annotations

import re

import pytest

from shtum.detectors.rules._dialects import compile_pattern
from shtum.detectors.rules._filters import Context, parse


TEXT = "first line\nkey=qk_secret_value # note\nlast line"
MATCH = Context(TEXT, 11, 27, "qk_secret_value")


def run(program: str, context: Context = MATCH) -> tuple[bool, str | None]:
    """Whether `program` discards the match in `context`, and the confidence it set."""

    return parse(program, compile_pattern).discards(context)


@pytest.mark.parametrize(
    ("program", "discards"),
    [
        ('len(finding["secret"]) == 15', True),
        ('let s = finding["secret"];\nlet n = len(s);\nn > 20 || n < 10', False),
        ('split(finding["line"], " ")[1] == "#"', True),
        ('join(split("a,b", ","), "+") == "a+b"', True),
        ('finding["fragment_raw"][max(finding["match_start_idx"] - 5, 0):11] == "line\\n"', True),
        ('finding["fragment_raw"][:5] == "first"', True),
        ('len(finding["secret"]) > 3 ? false : true', False),
        ('!matchesAny(finding["secret"], [`^qk_`, `^xx_`])', False),
        ('filter.findMatch(finding["line"], `#\\s*\\w+`) == "# note"', True),
        ('containsAny(finding["secret"], ["SECRET"])', True),
        ('true || finding["absent"]', True),
        ('false && finding["absent"]', False),
        ('attributes["path"] == ""', True),
        ('// a comment\nentropy(finding["secret"]) <= 3.5', True),
    ],
)
def test_a_program_decides_as_the_language_reads(program: str, discards: bool) -> None:
    assert run(program) == (discards, None)


def test_set_confidence_reports_the_level_it_set() -> None:
    assert run('let _ = filter.setConfidence("medium");\nfalse') == (False, "medium")


@pytest.mark.parametrize(
    ("program", "subject"),
    [
        ('lower(finding["secret"])', "'lower'"),
        ("unbound == 1", "'unbound'"),
        ('matchesAny(finding["secret"], [finding["line"]])', "matchesAny"),
        ('finding["secret"] ~ 1', "'~ 1'"),
        ('filter.setConfidence("certain")', None),
    ],
)
def test_a_program_outside_the_language_is_refused(program: str, subject: str | None) -> None:
    if subject is None:
        with pytest.raises(ValueError, match="'certain'"):
            run(program)
    else:
        with pytest.raises(ValueError, match=re.escape(subject)):
            parse(program, compile_pattern)


@pytest.mark.parametrize(
    ("secret", "fails"),
    [
        ("carpetbagger42", True),
        ("kX9q2Zv7" + "Lr4Tp8Wn", False),
    ],
)
def test_token_efficiency_fails_a_secret_holding_a_dictionary_word(
    secret: str,
    fails: bool,
) -> None:
    context = Context(secret, 0, len(secret), secret)

    assert run('filter.failsTokenEfficiency(finding["secret"])', context) == (fails, None)
