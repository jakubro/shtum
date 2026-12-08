# Reading the accuracy page

[Measured accuracy](../ACCURACY.md) publishes how often shtum is right and wrong, on data labelled by someone other than shtum, with every loss shown beside every gain. This page explains what each section measures, how to read a precision, a recall and an interval, which datasets the numbers rest on, and what the page does not tell.

## What each section measures

| Section | Measures | Against |
|---|---|---|
| Per entity | `Scanner.classify`: whether a field's verdict names the entity the field is labelled with | Hold-out columns of labelled datasets, real and generated |
| Do scores mean what they say | Whether a verdict's score is the precision it claims | The same verdicts, bucketed by score |
| Adjudicated verdicts | `classify` with a local model settling disputed fields | Replayed recorded answers of each model |
| Secrets and names in text | `Scanner.scan`: credentials found in lines of code and in generated lines, and person names and financial entities found in documents | Spans and rows labelled by people or by a generator |
| Language packs | The shipped language packs, one by one | A hold-out set labelled by each language's own markup, where one exists |
| Head to head | The same data run through other tools at pinned versions | The same labels |
| PIIMB | Characters masked in free-text sentences | PIIMB's own character-level scorer |
| Limits | What the numbers above do not support | |

## Precision and recall

For a field, the verdict is one entity or none. A field the verdict leaves without an entity counts as predicting none. For an entity:

- **Precision** is the share of the verdicts naming it that were right: correct over predicted. A precision of 0.9 means nine in ten verdicts for the entity named the right one.
- **Recall** is the share of the columns labelled with it that were found: correct over labelled. A column the verdict missed, or named as something else, lowers it.

The two answer different questions. A scanner that predicts only when sure has high precision and low recall; one that predicts everywhere has the reverse. The page lists both, and where a pack or a detector is weak it lists that as plainly as where it is strong.

In text, a predicted span is correct under two rules, shown as two sets of columns: exact, where it equals a labelled span, and overlap, where it shares a character with one. PIIMB's metrics differ again: they count characters and ignore labels, merging overlapping and adjacent spans first. Its precision is the share of masked characters that were to be masked, its recall the share of characters to be masked that were masked, its F2 weighs recall twice as much as precision, and its false-positive rate is the share of all other characters that were masked.

## Intervals

A precision or a recall over a count of fields, rows or spans carries a 95% Wilson score interval, written after it as `(low-high)`: the range of true values consistent with the count. PIIMB's character-level figures carry none. The interval narrows as the number of cases grows, so the same precision reads differently:

<!-- generated:intervals -->
| Correct | Predicted | Precision, with its interval |
|---|---|---|
| 2 | 2 | 1.000 (0.34-1.00) |
| 20 | 20 | 1.000 (0.84-1.00) |
| 200 | 200 | 1.000 (0.98-1.00) |
| 18 | 20 | 0.900 (0.70-0.97) |
| 180 | 200 | 0.900 (0.85-0.93) |
| 900 | 1000 | 0.900 (0.88-0.92) |
<!-- /generated:intervals -->

An entity with two labelled columns and a precision of 1.000 may have a true precision that is well below 0.5, so the interval is the figure to read, and a row with few cases says little however high its point value. A dash stands where nothing was predicted or labelled and so no ratio exists.

## Do scores mean what they say

A verdict's score is the precision measured for evidence like it. The section tests that by bucketing verdicts by score and comparing each bucket's precision with the mean score of the verdicts in it. On the real and the adjudicated hold-out, a bucket's precision may not fall far below the bucket under it, and an entity with enough verdicts in a bucket stays close to the bucket's precision; a test holds both, buckets with too few verdicts aside. The expected calibration error is the gap between a bucket's precision and its mean score, averaged over the verdicts in the pool.

The synthetic hold-out is shown and not held to these properties, since scores are fitted to mean precision on real columns. A low precision on it, in a bucket of a few dozen verdicts, tells where generated data differs from real data, not that scores are wrong on real columns.

## The datasets

Every row of the datasets table names how the data was labelled, because a figure is only as good as its labels:

- **Real columns labelled by the data's own markup or by people**: SOTAB's web tables (labelled by the sites' schema.org markup), the UCI repository's demographic variables (the donors' variable tags) and the TRL Lab tables (human annotators). These are the sets the page holds scores to.
- **Real columns labelled by a model**: SchemaPile's schemas are labelled by an LLM from each column's name, type and siblings, and carry no values. Its figures show how a name's reading agrees with that labeller, and the page publishes only the `financial` entities from its hold-out, with the limit stated beside them.
- **Generated data labelled by its generator**: Nemotron-PII's documents, tables generated from a fixed seed and the tables built so that names and values disagree. They serve entities no real column is labelled with, and they measure evidence the fit has seen, since the hold-out and the training tables come from one generator.

Calibration and weights are fitted on the training splits, or on the dev halves where a set is split in two by table. The figures on the page are the hold-out halves, which the fit never read. Changes to name packs are found on the dev half alone, which is not published, and the hold-out only measures them. [The numbers behind a verdict](numbers.md) lists which sets each weight and curve was fitted on.

## What the page does not tell

- **Scores on data unlike these.** Calibration is fitted on the sets above, so scores on data unlike them can overstate precision. The page is a measurement on public datasets, not on a particular warehouse or file store.
- **Names where a set has none.** SOTAB's columns carry no names, so SOTAB measures what values alone reveal. Values alone find no person names, and find postal addresses and postcodes only in the formats of the US, the UK, Canada, Australia and Ireland.
- **Packs without counts.** A language pack with dev data only publishes no counts, only the size of that data; a pack no labelled column reaches is not measured at all. Where a hold-out set exists its few labelled columns give wide intervals.
- **Adjudication on natural data.** The natural hold-out sets hold few fields that the dispute rule puts to a model, so they measure adjudication little. The generated disputed tables measure it as their generator writes disputes.
- **A model's own training data.** The NER extra's model names Nemotron-PII as its training dataset, so its figures on that dataset come from data in its training distribution.
- **Other tools' settings.** The head-to-head rows run each tool as configured on the page, at its pinned version, with live validation off for the secret scanners. A different configuration is a different row.
- **PIIMB's honour system.** PIIMB's test sets are public and its benchmark runs on an honour system. The page publishes no text of PIIMB's data. A shtum finding of at least 0.5 masks its span, and shtum's scores are not adjusted to the thresholds PIIMB runs other tools at.
