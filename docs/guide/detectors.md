# Adding a detector

A detector is anything with a `name`, the `entities` it may report, and one method. A value detector finds spans in text; a field detector concludes what a whole field holds from its name and siblings. `Scanner([*Scanner().detectors, mine])` runs it beside the built-in set. The contracts are in the [Python API reference](../reference/api.md#detector-contracts).

## A value detector

A value detector's `detect(texts)` returns one list of findings per text, in order. This one finds loyalty numbers written `LN-` and eight digits:

```python
import re
from collections.abc import Sequence

from shtum import Finding, Scanner, Taxonomy

LOYALTY_RE = re.compile(r"\bLN-\d{8}\b")


class LoyaltyNumbers:
    name = "loyalty"
    entities = frozenset({"loyalty_number"})

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        return [
            [
                Finding("loyalty_number", m.start(), m.end(), 0.8, self.name)
                for m in LOYALTY_RE.finditer(text)
            ]
            for text in texts
        ]
```

Every entity a detector declares must be known to the taxonomy. `loyalty_number` is not built in, so `Taxonomy.extend` adds it under a group:

```python
taxonomy = Taxonomy().extend("loyalty_number", ["personal"])
scanner = Scanner([*Scanner().detectors, LoyaltyNumbers()], taxonomy=taxonomy)

scanner.scan("Member LN-20481733 joined in March.")
```

```text
[Finding(entity='loyalty_number', start=7, end=18, score=0.8, detector='loyalty', special_use=None, decoded=())]
```

A `Scanner` built with a detector whose entity the taxonomy does not hold raises `ValueError` naming the detector and the entity. An entity that is already built in is used as it stands, with no `extend`.

A finding's `start` and `end` count code points into the text `detect` received. `score` runs from 0 to 1 and is the detector's own judgement of how sure it is; the built-in detectors score in tiers by how much proves the match, from a pattern alone to a checksum. A finding of an entity another detector also finds overlapping it is resolved by the rules in [scanning text and values](text-and-values.md#where-findings-overlap).

## A field detector

A field detector's `assess(field, siblings)` returns signals about a field: an entity, a score from -1 to 1 and a `detail` saying what the detector read. A score below zero argues against the entity. `siblings` are the other fields sharing the field's parent path.

```python
from shtum import Field, Signal


class LoyaltyNames:
    name = "loyalty-names"
    entities = frozenset({"loyalty_number"})

    def assess(self, field: Field, siblings: Sequence[Field]) -> list[Signal]:
        if field.path[-1].lower().endswith("loyalty_id"):
            return [Signal("loyalty_number", 0.9, self.name, "loyalty_id name")]

        return []
```

Both run in one scanner, and a field's verdict gathers their evidence:

```python
scanner = Scanner([*Scanner().detectors, LoyaltyNumbers(), LoyaltyNames()], taxonomy=taxonomy)

members = Field(("shop", "members", "member_loyalty_id"), ("LN-20481733", "LN-20481734"))

verdict = scanner.classify([members])[0]

print(verdict.entity, round(verdict.score, 4))

for piece in verdict.support:
    print(piece.detector, piece.detail, piece.contribution)
```

```text
loyalty_number 0.9999
loyalty None 1.1042
loyalty-names loyalty_id name 0.6845
```

The first line of support is the value detector's, with the share of distinct values it matched; the second is the field detector's signal. Each contribution is a weight times the score or evidence, and the two sum to the fused score that calibration turns into 0.9999. An entity with no weights or calibration curve of its own takes those of the top-level group above it, here `personal`. [The numbers behind a verdict](../how-it-works/numbers.md) explains both.

## From the command

`shtum scan` runs a detector of your own through a [config file](../CONFIG.md): the entity is declared under `[entities]`, and the detector is named by the module and class that hold it, with its constructor's keyword arguments.

```toml
[entities]
loyalty_number = ["personal"]

[[detectors]]
use = "acme_shtum.loyalty:LoyaltyNumbers"
```

The module is importable where `shtum` runs. A config found by the search runs this code only once `shtum trust` recorded it; `Scanner.from_config(path)` builds the same scanner in Python.

## What the scanner checks

The scanner refuses a detector's output that breaks the contract and names the detector in the message:

| Output | Raises |
|---|---|
| Anything but a list of results per text | `TypeError` |
| A different number of results than texts | `ValueError` |
| An item that is not a `Finding` or `Signal` | `TypeError` |
| A span outside its text | `ValueError`, such as `detector 'broken' reported span 0-999 in a text of 3 code points` |
| A score outside 0 to 1 (a signal's outside -1 to 1) | `ValueError` |
| An entity the detector does not declare | `ValueError` |
| Two detectors with one `name` | `ValueError` at construction |

An exception a detector raises propagates with a note naming it.
