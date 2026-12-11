# Scanning text and values

`Scanner.scan` finds sensitive data in one string, and `Scanner.scan_values` in each of many values. Both return findings; neither decides what to do with them. This guide covers what a finding holds, how to filter findings, and what the scanner reads beyond the plain text of a value. The exact signatures are in the [Python API reference](../reference/api.md).

## Findings

```python
from shtum import Scanner

scanner = Scanner()

text = (
    "Billing contact: Ana Ruiz <ana.ruiz@example.com>, card 4111 1111 1111 1111, host 192.168.1.20"
)

for finding in scanner.scan(text):
    print(
        finding.entity, finding.score, finding.special_use, repr(text[finding.start : finding.end])
    )
```

```text
email_address 0.8 reserved domain 'ana.ruiz@example.com'
payment_card_number 0.95 test card '4111 1111 1111 1111'
ip_address 0.8 private address '192.168.1.20'
```

| Part | Holds |
|---|---|
| `entity` | An id from the [taxonomy](../reference/entities.md) |
| `start`, `end` | The span, counted in code points, so `text[start:end]` is the value in any string |
| `score` | How sure the detector is, from 0 to 1. [Detectors](../reference/detectors.md) lists the scores each assigns |
| `detector` | The detector behind the finding: `formats`, `credentials`, `randomness`, `betterleaks:<rule id>` and so on |
| `special_use` | Why the value is reserved or published for testing, or `None` |
| `decoded` | The encodings the finding was found under, or empty |

The three findings above are all marked: `example.com` is reserved for documentation, `4111 1111 1111 1111` is a card number payment processors publish for testing, and `192.168.1.20` is a private address. A marked finding is kept so a caller can see it; whether it matters is the caller's call.

## Filtering findings

shtum returns every finding and a score for each; the threshold is the caller's. The command counts an item when its score is at least 0.5 and its value is not special-use, and the same rule in Python is:

```python
counted = [f for f in scanner.scan(text) if f.score >= 0.5 and f.special_use is None]
```

A finding that a checksum or a numbering plan validates scores higher than one that only a pattern or a structure supports, so a stricter threshold keeps the findings with the most behind them. [The numbers behind a verdict](../how-it-works/numbers.md) lists the tiers.

## Replacing findings

shtum reports spans and replaces nothing. A scrubber that swaps each finding for its entity works from the end of the text, so the spans of the earlier findings stay valid:

```python
line = "2026-12-07 INFO login ok user=ana.ruiz@example.com from 8.8.8.8 card 4111 1111 1111 1111"

for finding in sorted(scanner.scan(line), key=lambda found: found.start, reverse=True):
    line = line[: finding.start] + f"[{finding.entity}]" + line[finding.end :]

print(line)
```

```text
2026-12-07 INFO login ok user=[email_address] from [ip_address] card [payment_card_number]
```

The loop replaces the marked findings too; filtering on `special_use` first, as in [Filtering findings](#filtering-findings), leaves a test value in place.

## Values, bytes and nulls

```python
scanner.scan_values([b"mail ana.ruiz@example.com", None, 42, "no"])
```

```text
[[Finding(entity='email_address', start=5, end=25, score=0.8, detector='formats', special_use='reserved domain', decoded=())], [], [], []]
```

- The result holds one list per value, in input order.
- `None` holds nothing.
- `bytes` are decoded as UTF-8, an invalid sequence read as U+FFFD, and offsets count code points of the decoded text.
- Any other value is scanned as `str(value)`.
- Each distinct text reaches each detector once.
- A bare `str` or `bytes` is one value, not a sequence: `scan_values("abc")` raises `TypeError`, and `scan("abc")` takes it.

## Series

A pandas, polars or pyarrow series, or any other series narwhals reads, returns a frame of its own library, one row per finding. This needs the `frames` extra.

```python
import pandas as pd

scanner.scan_values(pd.Series(["ana.ruiz@example.com", "plain", "+44 20 7946 0958"]))
```

```text
   value_index         entity  start  end  score detector      special_use decoded
0            0  email_address      0   20   0.80  formats  reserved domain     NaN
1            2   phone_number      0   16   0.95  formats              NaN     NaN
```

`value_index` is the row's position in the series; `decoded` joins the encodings with commas. A value without a finding has no row.

## Names attached to values

A name attached to a value in text — `key: value`, `key=value`, a quoted pair, a JSON key, an `INSERT` column list, a header line — is read as a field's name is, and the other names of its block are its siblings.

```python
scanner.scan("dob=1990-04-12")
```

```text
[Finding(entity='date_of_birth', start=4, end=14, score=0.9314, detector='names:en', special_use=None, decoded=())]
```

The finding spans the value, not the name, and is scored as a field of that name would be. A value is a finding only when it is plausible for what the name says: a password of four characters or more, a name made of letters. It is never one when it is a reference such as `${DB_PASSWORD}` or a placeholder such as `<your-token-here>`.

## Encoded values

A run of base64 (standard or URL-safe), percent-encoding or hex that decodes to readable text is decoded and scanned again, up to five encodings deep.

```python
import base64

payload = base64.b64encode(b"contact ana.ruiz@example.com or +44 20 7946 0958").decode()

scanner.scan(f"payload={payload}")
```

```text
[Finding(entity='email_address', start=8, end=72, score=0.8, detector='formats', special_use='reserved domain', decoded=('base64',)),
 Finding(entity='phone_number', start=8, end=72, score=0.95, detector='formats', special_use=None, decoded=('base64',))]
```

A finding found inside base64 or hex is reported over the whole encoded run, since its position inside the decoded text means nothing in the original; one found inside percent-encoding is reported over the part encoding it. `decoded` names the encodings and never shows the decoded value. Decoded text holding nothing is dropped.

## Where findings overlap

Where findings outside an encoded run overlap, each code point goes to the entity with the longest chain of groups above it in the taxonomy, then the higher score, the lower entity id and the lower detector name; overlapping findings of one entity become one. Findings decoded from an encoded run are not merged with the others; findings of one entity on the same span become one, a finding that is not special-use outranking one that is, then the higher score. A `secret` finding, random-looking text no more specific entity explains, is dropped wherever a finding of another entity overlaps it.
