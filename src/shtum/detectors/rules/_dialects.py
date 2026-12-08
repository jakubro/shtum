"""RE2 patterns in the dialects that run them: Python's `re`, and the polars and pyarrow engines."""

from __future__ import annotations

import re
import warnings


__all__ = ["compile_pattern", "engine_pattern", "python_pattern"]

_POSIX_CLASSES = {
    "alnum": "0-9A-Za-z",
    "alpha": "A-Za-z",
    "ascii": "\\x00-\\x7f",
    "blank": "\\t ",
    "cntrl": "\\x00-\\x1f\\x7f",
    "digit": "0-9",
    "graph": "!-~",
    "lower": "a-z",
    "print": " -~",
    "punct": "!-/:-@\\[-`{-~",
    "space": "\\t\\n\\v\\f\\r ",
    "upper": "A-Z",
    "word": "0-9A-Za-z_",
    "xdigit": "0-9A-Fa-f",
}
# RE2's `\s` lacks the vertical tab Python's ASCII `\s` holds, so pyarrow translates it too.
_ASCII_MEMBERS = {"w": "0-9A-Za-z_", "d": "0-9", "s": "\\x09-\\x0d "}
_INLINE_FLAGS_RE = re.compile(r"\(\?([a-zA-Z-]+)\)")
_SCOPED_FLAGS_RE = re.compile(r"\(\?([a-zA-Z-]+):")
_GROUP_RE = re.compile(r"\(\?()(?::|P?<[A-Za-z_]\w*>)")
_REPEAT_RE = re.compile(r"\{(?:0|[1-9]\d*)(?:,(?:0|[1-9]\d*)?)?\}")
_HEX_ESCAPE_RE = re.compile(r"\\x[0-9a-fA-F]{2}")
_ESCAPES = frozenset("bBdDsSwWnrtfvAz")
_CLASS_ESCAPES = frozenset("dDsSwWnrtfv")
_READ_ALIKE_FLAGS = frozenset("is-")
_NAMED_GROUP_RE = re.compile(r"\(\?<([A-Za-z_]\w*)>")
_MULTILINE_RE = re.compile(r"\(\?[a-zA-Z-]*m")


def python_pattern(pattern: str) -> str:
    """Translate an RE2 pattern into Python's dialect; it means the same only under `re.ASCII`."""

    multiline = bool(_MULTILINE_RE.search(pattern))
    out: list[str] = []
    scoped: list[list[str]] = [[]]
    in_class = False
    index = 0

    while index < len(pattern):
        char = pattern[index]

        if char == "\\":
            escape = pattern[index : index + 2]

            if escape[1:] in {"p", "P", "Q", "C"}:
                message = f"no Python equivalent for {escape}"

                raise ValueError(message)

            out.append("\\Z" if escape == "\\z" and not in_class else escape)
            index += 2
        elif in_class:
            if pattern.startswith("[:", index):
                end = pattern.index(":]", index)
                name = pattern[index + 2 : end]

                if name not in _POSIX_CLASSES:
                    message = f"no Python equivalent for [:{name}:]"

                    raise ValueError(message)

                out.append(_POSIX_CLASSES[name])
                index = end + 2
                continue

            in_class = char != "]"
            out.append(char)
            index += 1
        elif char == "[":
            in_class = True
            opening = "[^" if pattern.startswith("[^", index) else "["
            out.append(opening)
            index += len(opening)

            if pattern.startswith("]", index):
                out.append("\\]")
                index += 1
        elif flags := _INLINE_FLAGS_RE.match(pattern, index):
            if "U" in flags.group(1):
                message = "no Python equivalent for the ungreedy flag"

                raise ValueError(message)

            # Go's flags hold to the end of the enclosing group; Python takes them only up front.
            if index == 0:
                out.append(flags.group())
            else:
                out.append(f"(?{flags.group(1)}:")
                scoped[-1].append(flags.group(1))

            index = flags.end()
        elif named := _NAMED_GROUP_RE.match(pattern, index):
            out.append(f"(?P<{named.group(1)}>")
            scoped.append([])
            index = named.end()
        elif char == "(":
            out.append(char)
            scoped.append([])
            index += 1
        elif char == ")":
            out.append(")" * (len(scoped.pop()) + 1))
            index += 1
        elif char == "|":
            # The flags also hold for the alternatives after this one, so their groups reopen there.
            out.append(")" * len(scoped[-1]) + "|" + "".join(f"(?{flag}:" for flag in scoped[-1]))
            index += 1
        elif char == "$" and not multiline:
            out.append("\\Z")
            index += 1
        else:
            out.append(char)
            index += 1

    return "".join(out) + ")" * len(scoped[0])


def engine_pattern(pattern: str, engine: str) -> str | None:
    """Translate an RE2 pattern for `engine` to match wherever Python does, or more; else None.

    Only syntax every dialect reads alike is translated; anything else gives None.
    """

    if _MULTILINE_RE.search(pattern):
        return None

    out: list[str] = []
    ignoring = [False]
    index = 0

    while index < len(pattern):
        char = pattern[index]

        if char == "\\":
            escape = _escape(pattern, index, in_class=False)

            if escape is None or escape == "\\W" and ignoring[-1]:
                return None

            out.append(_engine_escape(escape[1:], engine, in_class=False) or escape)
            index += len(escape)
        elif char == "[":
            end = _class_end(pattern, index)
            translated = end and _engine_class(pattern[index:end], engine, ignoring=ignoring[-1])

            if not isinstance(translated, str):
                return None

            out.append(translated)
            index = end
        elif char == "{":
            if (repeat := _REPEAT_RE.match(pattern, index)) is None:
                return None

            out.append(repeat.group())
            index = repeat.end()
        elif pattern.startswith("(?", index):
            if flags := _INLINE_FLAGS_RE.match(pattern, index):
                ignoring[-1] = _ignores_case(flags.group(1), ignoring[-1])
            elif flags := _SCOPED_FLAGS_RE.match(pattern, index):
                ignoring.append(_ignores_case(flags.group(1), ignoring[-1]))
            elif flags := _GROUP_RE.match(pattern, index):
                ignoring.append(ignoring[-1])
            else:
                return None

            if not set(flags.group(1)) <= _READ_ALIKE_FLAGS:
                return None

            out.append(flags.group())
            index = flags.end()
        else:
            if char == "(":
                ignoring.append(ignoring[-1])
            elif char == ")":
                ignoring.pop()

            out.append(char)
            index += 1

    return "".join(out)


def compile_pattern(pattern: str) -> re.Pattern[str]:
    """Compile the RE2 `pattern` for Python's `re`, in ASCII mode."""

    return re.compile(python_pattern(pattern), re.ASCII)


def _escape(pattern: str, index: int, *, in_class: bool) -> str | None:
    if hexed := _HEX_ESCAPE_RE.match(pattern, index):
        return hexed.group()

    letter = pattern[index + 1]
    named = letter in (_CLASS_ESCAPES if in_class else _ESCAPES)

    if not named and (letter.isalnum() or not letter.isascii() or letter in "<>"):
        return None

    if not in_class and letter in "bB" and pattern.startswith("{", index + 2):
        return None

    return pattern[index : index + 2]


def _class_end(pattern: str, start: int) -> int:
    index = start + 1 + pattern.startswith("^", start + 1)
    index += pattern.startswith("]", index)

    while index < len(pattern) and pattern[index] != "]":
        if pattern.startswith("[:", index):
            index = pattern.index(":]", index) + 2
        else:
            index += 2 if pattern[index] == "\\" else 1

    return index + 1 if index < len(pattern) else 0


def _engine_class(text: str, engine: str, *, ignoring: bool) -> str | None:
    negated = text.startswith("[^")
    body = text[2 if negated else 1 : -1]
    out = ["[^" if negated else "["]
    escaped: set[str] = set()
    index = 0

    if body.startswith("]"):
        out.append("\\]")
        index = 1

    while index < len(body):
        if body[index] == "\\":
            if (escape := _escape(body, index, in_class=True)) is None:
                return None

            escaped.add(escape[1])
            out.append(_engine_escape(escape[1], engine, in_class=True) or escape)
            index += len(escape)
        elif body.startswith("[:", index):
            end = body.index(":]", index) + 2
            out.append(body[index:end])
            index = end
        else:
            out.append(body[index])
            index += 1

    plain = re.sub(r"\[:[a-z]+:\]", "", re.sub(r"\\.", "", body))

    # polars reads `[`, `&&`, `--` and `~~` inside a class as nested classes and set operations.
    if engine == "polars" and any(token in plain for token in ("[", "&&", "--", "~~")):
        return None

    # Python's translation spells a POSIX class out, so a `-` beside one makes a range RE2 lacks.
    if re.search(r"-\[:|:\]-", body):
        return None

    # Case folding widens a class (k and s gain the Kelvin sign and long s); negated, it narrows.
    if ignoring and ("W" in escaped or negated and (escaped & set("SD") or _folds_wider(body))):
        return None

    # RE2's `\S` holds the vertical tab Python's ASCII `\S` leaves out.
    if engine == "pyarrow" and negated and "S" in escaped:
        return None

    return "".join(out) + "]"


def _folds_wider(body: str) -> bool:
    if not body.isascii() or re.search(r"\\x[89a-fA-F]", body):
        return True

    literal = "\\" + body if body.startswith("^") else body

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        held = re.compile(python_pattern(f"[{literal}]"), re.ASCII | re.IGNORECASE)

    return any(held.fullmatch(char) for char in "ks")


def _ignores_case(flags: str, ignoring: bool) -> bool:
    on, _, off = flags.partition("-")

    return (ignoring or "i" in on) and "i" not in off


def _engine_escape(letter: str, engine: str, *, in_class: bool) -> str | None:
    members = _ASCII_MEMBERS.get(letter.lower())

    if members is None:
        return (
            f"(?-u:\\{letter})" if engine == "polars" and letter in "bB" and not in_class else None
        )

    if engine == "pyarrow" and letter != "s":
        return None

    if letter.isupper():
        return f"[^{members}]"

    return members if in_class else f"[{members}]"
