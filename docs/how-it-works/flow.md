# From a value to a finding, from a field to a verdict

shtum has two paths. A value goes through the value detectors and comes out as findings: spans, each with an entity and a score. A field goes through the field detectors and the findings of its values and comes out as one verdict. The field path runs the value path first, on every distinct value of every field, so the two share every stage up to the findings.

## From a value to a finding

```mermaid
flowchart TD
    input["a value: str, bytes, None or any other object"] --> text["text: None holds nothing, bytes are decoded as UTF-8, anything else is str()"]
    text --> distinct["distinct texts, each read once"]
    distinct --> detect["value detectors: formats, credentials, rules, randomness and any added"]
    detect --> keyed["names attached to values: key: value, key=value, JSON keys, INSERT lists, headers"]
    detect --> decode["encoded runs: base64, percent-encoding, hex, decoded and run through this path inside the decoded text, each finding inside bypassing the outer overlap, check and mark stages"]
    detect --> explained["a secret that another finding explains is dropped"]
    keyed --> explained
    decode --> explained
    explained --> merge["overlaps outside encoded runs resolved: one entity per code point"]
    merge --> checked["token checksums and structures checked"]
    checked --> marked["reserved and published test values marked"]
    marked --> findings["findings: entity, span, score, detector, special_use, decoded"]
```

1. **Text.** `None` holds nothing, `bytes` are decoded as UTF-8 with an invalid sequence read as U+FFFD, and any other object is read as `str(value)`. Each distinct text is read once, however many values or fields hold it.
2. **Value detectors.** Each detector in the scanner reads the distinct texts and returns findings. `Formats` proves emails, phone numbers, cards, IBANs, national ids and the rest by checksum, grammar or numbering plan; `Credentials` finds what declares itself a credential; `Rules` runs the vendored provider rules; `Randomness` flags random-looking strings. The scanner refuses any result that breaks the detector contract. A pandas, polars or pyarrow column's texts can run the pattern prechecks in the dataframe library's own engine.
3. **Names attached to values.** A name attached to a value in the text, `password: ...` or `dob=...`, is read as a field of that name by the field detectors, the other names of its block as siblings. The value becomes a finding of the entity the name gives, scored as a field of that name would be, when it is plausible for that entity and neither a reference such as `${X}` nor a placeholder such as `<your-token>`, and no finding of the same entity already covers it.
4. **Encoded runs.** A run of base64, percent-encoding or hex that decodes to readable text is scanned again, up to five encodings deep. A finding inside spans the whole run, or for percent-encoding the part encoding what it found, names the encodings in `decoded` and never shows the decoded value. A decoded finding is dropped when a finding of the same entity, or one under it, already overlaps it in the plain text, and decoded findings of one entity on one span become one: a finding that is not special-use wins, then the higher score, so a real address encoded beside a reserved one is not marked. It then skips the overlap, check and mark stages that follow: it went through them inside the decoded text.
5. **Explained secrets.** A `secret` finding, random-looking text no more specific entity explains, is dropped wherever a finding of another entity overlaps it.
6. **Overlaps.** Where findings outside an encoded run overlap, each code point goes to the entity with the longest chain of groups above it in the taxonomy, then the higher score, the lower entity id and the lower detector name. Overlapping findings of one entity become one.
7. **Checks.** A GitHub, npm or PyPI token is checked against the checksum or structure its format defines, offline: a passing token is raised to the validated tier, a failing one is marked in `special_use`.
8. **Marks.** A value a standard reserves or a vendor publishes for testing is marked in `special_use`: a loopback address, an email at `example.com`, a test card. The finding is kept.

## From a field to a verdict

```mermaid
flowchart TD
    field["a field: path, values, type hint"] --> findings["findings of each distinct value, from the value path"]
    field --> signals["field detectors: signals from the field's name, its table's name and its siblings' names"]
    field --> kind["type: what the field may hold"]
    findings --> evidence["evidence per candidate: entities, and groups the values spread across"]
    signals --> evidence
    kind --> evidence
    evidence --> fused["each piece weighted by its kind: the fused score"]
    fused --> curve["calibration curve: the fused score becomes a precision"]
    curve --> rank["ranking and the verdict threshold"]
    rank --> verdict["verdict: entity, score, alternates, support, leaks"]
    rank -->|"name and values point two ways"| pick["adjudicator's pick"]
    pick --> again["fused again, read off the adjudicated curve"]
    again --> verdict
```

1. **Findings of the values.** The distinct values of every field in the call go through the value path once, together.
2. **Siblings.** Fields sharing a parent path are siblings. A field's siblings are the other fields whose path has the same segments before the last.
3. **Signals.** Each field detector reads the field and its siblings and returns signals: an entity, a score from -1 to 1 and a detail naming what it read. The signals of several language packs for the same word count once.
4. **Type.** A field's type hint, or else its values' Python types or spellings, gives it a kind. A numeric, temporal, boolean or UUID field holds only what such a type can carry, and a boolean field or a small integer field also a category its name names. A field whose type allows nothing gets no entity.
5. **Candidates and evidence.** The candidates are the entities found in the values, the groups the values spread across, the entities a signal names and an adjudicator's pick. A value entity's evidence is its best finding score times the share of the field's distinct values holding it, a credential's the best score alone. A group is a candidate when its entities together hold most of the distinct values and none directly under it holds four fifths of them.
6. **Fusion.** Each piece of evidence adds its amount times the weight fitted for its kind and the candidate. The sum is the fused score. [The numbers behind a verdict](numbers.md) lists the weights.
7. **Calibration.** The fused score is read off the candidate's calibration curve: its own, its group's or the pooled one. The reading is the candidate's score, the precision measured for such evidence.
8. **Ranking.** A group is dropped when the values give an entity under it evidence as strong as its own, and any other group when an entity under it fuses as high. Candidates are ranked by score; on a tie, the one its values back comes first, then the more specific entity. A group scoring at least the threshold takes the place of the entity under it, unless the field's name names that entity and it holds most of the group's values. The highest score at or above the threshold is the verdict and the rest are its alternates; a field with no such candidate has no entity.
9. **Support and leaks.** The verdict's support lists each piece of evidence with its contribution; its leaks list each entity the values hold beyond the verdict, however few of them do.
10. **Adjudication.** With an adjudicator, a field whose name and values name unrelated entities, or whose top two unrelated candidates are close, is put to it. A pick that differs from the verdict adds to that candidate's fused score; a group pick also halves the fused score of each entity under it. The field is fused again and read off the curves fitted for such verdicts. The deterministic verdict stands when that leaves the field without an entity, and when a group pick covered other candidates and fusing again ends on an entity neither offered nor the deterministic one.

The stages above are the contract; the modules that carry them are listed in the [architecture](../ARCHITECTURE.md).
