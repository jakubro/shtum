# Reading the accuracy page

[Measured accuracy](../ACCURACY.md) publishes how often shtum is right and wrong, on data labelled by someone other than shtum, with every loss shown beside every gain. This page explains what each section measures, how to read a precision, a recall and an interval, which datasets the numbers rest on, and what the page does not tell.

## What each section measures

| Section | Measures | Against |
|---|---|---|
| Per entity | `Scanner.classify`: whether a field's verdict names the entity the field is labelled with | Hold-out columns of labelled datasets, real and generated |
| Do scores mean what they say | Whether a verdict's score is the precision it claims | The same verdicts, bucketed by score |
| Raising the threshold | The precision and recall of the verdicts that score at least each threshold from 0.5 to 1.0 | The same verdicts, and the labelled columns of the real and the generated datasets |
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
- **F1** is the harmonic mean of the two: twice the correct count over the predicted and labelled counts added. A dataset's micro F1 is the F1 of the counts of every entity added together, so large entities decide it; its macro F1 is the mean of each entity's F1, so every entity listed weighs the same, however few columns it has.

The two answer different questions. A scanner that predicts only when sure has high precision and low recall; one that predicts everywhere has the reverse. The page lists both, and where a pack or a detector is weak it lists that as plainly as where it is strong.

In text, a predicted span is correct under two rules, shown as two sets of columns: exact, where it equals a labelled span, and overlap, where it shares a character with one. PIIMB's metrics differ again: they count characters and ignore labels, merging overlapping and adjacent spans first. Its precision is the share of masked characters that were to be masked, its recall the share of characters to be masked that were masked, its F2 weighs recall twice as much as precision, and its false-positive rate is the share of all other characters that were masked.

## Intervals

<!-- generated:intervals -->
![The 95% Wilson interval narrows as the count grows](accuracy-intervals.svg)

<details>
<summary>The figures the chart draws</summary>

| Correct | Predicted | Precision, with its interval |
|---|---|---|
| 2 | 2 | 1.000 (0.34-1.00) |
| 20 | 20 | 1.000 (0.84-1.00) |
| 200 | 200 | 1.000 (0.98-1.00) |
| 18 | 20 | 0.900 (0.70-0.97) |
| 180 | 200 | 0.900 (0.85-0.93) |
| 900 | 1000 | 0.900 (0.88-0.92) |

</details>
<!-- /generated:intervals -->

A precision or a recall over a count of fields, rows or spans carries a 95% Wilson score interval, written after it as `(low-high)`: the range of true values consistent with the count. PIIMB's character-level figures carry a bootstrap interval instead, described under [Paired tests and bootstrap intervals](#paired-tests-and-bootstrap-intervals). The interval narrows as the number of cases grows, so the same precision reads differently. The chart plots a precision of 1.0 and of 0.9 against the count of predictions on a logarithmic axis: the shaded band is the interval at each count, and the marked points, drawn with their whiskers, are the rows of the table folded beneath it.

An entity with two labelled columns and a precision of 1.000 may have a true precision that is well below 0.5, so the interval is the figure to read, and a row with few cases says little however high its point value. A dash stands where nothing was predicted or labelled and so no ratio exists.

## Paired tests and bootstrap intervals

Every tool in the head-to-head section ran on the same fields, rows and lines, so two tools' intervals overlapping does not decide whether they differ. Each head-to-head dataset ends, beneath its counts, with a paired test of shtum against every other tool except shtum's own NER extra, on the items both ran on. An item is right when:

- a field's verdict names the entity the field is labelled with, or names none where none is labelled;
- a labelled person-name span on TAB is found, exactly (a finding has its offsets) or by overlap (any finding shares a character with it, where the overlap columns pair each finding with at most one span), each rule tested on its own;
- a CredData row is flagged exactly when it is true;
- a secrets-bench line is flagged exactly when it holds a secret.

McNemar's exact test uses only the items one of the two got right and the other got wrong. Where `b` items only shtum got right and `c` items only the other tool got right, a difference of zero makes each of those items equally likely to fall on either side, and the two-sided p-value is twice the binomial tail of `min(b, c)` out of `b + c`, at most 1. Items both got right or both got wrong carry no evidence about the difference, so a test over many items can support a small gap and one over few items cannot support a large one. Holm's step-down correction adjusts the p-values of every test in the section together, and a difference is supported when its adjusted p-value is under 0.05. The `Favours` column names the tool right alone more often, and `neither` where the two counts are equal; every look-alike line on secrets-bench is flagged by no tool, so those lines add no discordant item. The test treats items as independent; rows of one CredData file and spans of one TAB document are not, so a p-value can be smaller than the data supports. A chart marks a tool's name with an asterisk where its difference from shtum is supported.

PIIMB counts characters, so the Wilson interval, which treats each case as independent, does not apply to its figures. A task's sentences are resampled as if they were independent: each figure carries the 2.5th to 97.5th percentile of the score over 10,000 resamples of the task's sentences, drawn with replacement to the task's size. Both configurations score the same draws, and the English average is the mean of its four tasks over each draw. The point figure is PIIMB's metric over the whole task, unchanged; the interval reflects which sentences were drawn, and leaves out errors in the labels themselves. Sentences built from one template are not independent, so the interval can be narrower than the data supports.

## Charts

A chart leads each table of the accuracy page and draws the table's own counts, with the table folded beneath it as the exact figures. A share carries the same 95% Wilson interval in the chart as in the table. The kinds:

- **A dot and its interval per row.** One row per entity, kind of credential or tool, the dot at the share and the bar across its interval, each row labelled with its labelled count. A row with nothing predicted or nothing labelled has no share to divide, so it is written `none predicted` or `none labelled` and drawn without a dot.
- **The precision-recall plane.** Each tool or category sits at its recall across and its precision up, with dashed curves of equal F1 behind it (equal F2 for PIIMB, which weighs recall twice as much as precision). A mark further up and to the right is better on both. Whiskers through a mark are its intervals both ways, and where a mark's area is sized, it follows the row count named in the legend. A mark with nothing predicted has no precision, so it is listed beneath the plane. Where shtum and its NER extra would land on the same spot, one mark carries both names.
- **Before and after.** Two dots on one row joined by a line: without and with a model, or exact and overlap matching, each with its interval. A hollow dot marks the first, and PIIMB's NER extra chart joins each task's default-install dot to its NER-extra dot.
- **The reliability diagram.** Each score bucket sits at its mean score across and its precision up, its area following the verdicts in the bucket, with a bar through the dot for the precision's interval. A dot on the dashed diagonal is a bucket whose score equals its precision; a dot below it is a bucket less precise than its score. The bars beneath count the verdicts per bucket on a logarithmic axis.
- **The threshold curve.** Precision and recall, each a dot with its interval, at each verdict threshold from 0.5 to 1.0 across, the shipped threshold marked by a dotted line.
- **Counts.** Bars on a logarithmic axis, since the sizes span several orders of magnitude; a count of 0 is written `none`.

`scripts/accuracy.py` writes the charts of the sections it writes beside the page under `docs/accuracy/`, and its check fails on a chart that differs from what the measurement draws. The head-to-head and PIIMB charts are drawn by `scripts/pages.py` from `docs/head-to-head.json` and `docs/piimb.json`, which `scripts/compare.py` records, and its check fails on a chart or a table that differs from those figures.

## Do scores mean what they say

A verdict's score is the precision measured for evidence like it. The section tests that by bucketing verdicts by score and comparing each bucket's precision with the mean score of the verdicts in it. The buckets hold near-equal numbers of verdicts: ten per pool, or fewer where a pool is small or holds fewer distinct scores. The verdicts of one score stay in one bucket, so a score held by more than a tenth of the pool makes its bucket larger, and the other buckets share the rest as evenly as the scores allow. Equal numbers keep every bucket's precision as well measured as the others, where buckets of fixed width put most verdicts in the top bucket and leave the rest to a few dozen. A bucket's precision carries its 95% Wilson interval, and a wide one marks a bucket that says little.

On the real and the adjudicated hold-out, a bucket's precision may not fall more than 0.1 below the bucket under it, and an entity with enough verdicts in a bucket stays within 0.2 of the bucket's precision; a test holds both. A bucket with too few verdicts, or with an interval wider than 0.2, is shown and left out of the first property, since its precision moves by more than the tolerance from one draw of verdicts to the next.

The expected calibration error is the gap between a bucket's precision and its mean score, averaged over the verdicts in the pool. Its interval is the range the middle 95% of 2000 resamples of the pool's verdicts give, each resample cut into buckets again, so it covers the choice of cuts as well as the choice of verdicts.

The synthetic hold-out is shown and not held to these properties, since scores are fitted to mean precision on real columns. A low precision on it, in a bucket of a few dozen verdicts, tells where generated data differs from real data, not that scores are wrong on real columns.

## Raising the threshold

The shipped verdict threshold is 0.5, and a verdict scores 0.5 at least. A higher threshold keeps only the verdicts scoring at least it, which trades recall for precision: precision is over the verdicts kept, and recall is over the labelled columns of the pool's datasets, so a column whose verdict falls under the threshold counts as missed. The section draws both for the real and the generated pool at thresholds from 0.5 to 1.0 in steps of 0.05, each with its interval. The adjudicated hold-outs have no curve, since they hold only the verdicts a model's answer changed and no count of labelled columns, and nothing below 0.5 is measured, since no verdict scores under it.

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
