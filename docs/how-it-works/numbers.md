# The numbers behind a verdict

A field's verdict rests on two kinds of number. Fitted numbers, which two files shipped with the package hold, are the weight of each kind of evidence and the curves that turn a sum of evidence into a score; a third shipped file, kept by hand, says what a field of each type may hold. Fixed numbers sit in the code and in the other files shipped with the package: thresholds and tiers set by hand or chosen from a sweep. This page lists every fitted number with how it was fitted and on which data, what the hand-kept file says each kind of field may hold, and the numbers the package's Python and TOML files write in the forms [What the check reads](#what-the-check-reads) names, each with what it is and how it was set; the package's other files are listed with the numbers they hold as a count and a range. That section also names the forms the check run by `just lint` leaves out. Worked examples follow three columns through the numbers. Every chart and table below is drawn from the shipped files and the code, and the worked examples are run live, so they follow a refit.

## From evidence to a score

1. Detectors give evidence about candidate entities. A field detector reads names and gives signals; a value detector gives findings, and a candidate's evidence from the values is the best finding score times the share of the field's distinct values holding it. A credential's is its best score alone, so one leaked key is never averaged away. A group's is the mean over the field's distinct values of the best score found under it.
2. Each piece of evidence has a kind, and the candidate has a weight for each kind. The piece contributes its weight times its amount. The contributions sum to the candidate's fused score, rounded to the places the calibration knots are fitted at.
3. The fused score is read off a calibration curve. The result is the candidate's score: the precision measured for evidence like it on labelled columns.
4. The highest score at or above the verdict threshold is the verdict. Of candidates scoring the same, one the field's values back comes first, then the more specific entity; a group that the values spread across takes the place of the entity under it, and an entity the field's name names that holds most of a group's values stays above the group.

A piece of evidence is one of six kinds.

| Kind | Evidence |
|---|---|
| `name` | A signal from the field's own name or its table's: a rule of a language pack matched |
| `sibling` | A signal from the name of a field sharing its parent path |
| `words` | Value words that name the entity on their own |
| `backs` | A value list or a numeric range that only backs a name |
| `values` | The evidence of the field's values |
| `lowers` | A signal against the entity, such as `company_name` for a person |

## Evidence weights

`src/shtum/classify/weights.toml` holds one weight per kind for the pooled fit, for each top-level group and for each entity with enough data. A candidate takes its entity's weights, else its group's, else the pooled ones.

How they were fitted: each candidate a training field's evidence offers gives one pair, its amount of each kind of evidence with whether the candidate, counted as its nearest built-in entity, is the field's label. A least-squares fit with no intercept, every weight at least 0 and a lowering's at most 0, gives the weights of all pairs, then of each top-level group and each entity with enough pairs; each is drawn towards the fit one level wider. The fit runs coordinate descent. A lowering keeps its starting weight, which no training column moves. The same data gives the same file. `scripts/fit_weights.py` writes it, and no recipe runs it.

The pairs come from the sets the calibration is fitted on, weighed the same way: each real set's field weighs one, and a synthetic set weighs one in total over the candidates no real column is labelled with. A set is named `<dataset>:<split>`; [Measured accuracy](../ACCURACY.md) describes each dataset, who labelled it and its licence, and its limits section says what each set serves.

<!-- generated:fit-settings -->
| Fit | Setting | Value | Meaning |
|---|---|---|---|
| Weights | pairs drawing a weight towards the wider fit | 50 | Each weight is drawn towards the fit one level wider as strongly as this many pairs would draw it |
| Weights | pairs for an entity of its own | 50 | An entity or group gets weights of its own only from this many pairs, and from 5 of them labelled correct |
| Weights | rounds | 200 | The most rounds of coordinate descent a fit runs |
| Weights | tolerance | 1e-06 | The fit stops before its last round once no weight moves by as much as this in a round |
| Calibration | pairs for a curve of its own | 50 | An entity or group gets a curve of its own only from this many pairs; with fewer it reads the wider curve |
| Calibration | seeds of the generated tables | 1 to 20 | The synthetic training set holds the generated tables of each seed in this range |
| Weights | file version | 1 | The version the fit writes into the weights file it rewrites; it moves no verdict |
| Weights | version in the shipped file | 1 | The version `weights.toml` carries; it moves no verdict |
| Calibration | file version | 5 | The version the fit writes into the calibration file it rewrites; it moves no verdict |
| Calibration | version in the shipped file | 5 | The version `calibration.toml` carries; it moves no verdict |
<!-- /generated:fit-settings -->

### Fitted weights

<!-- generated:weights -->
![The fitted weight of each kind of evidence, for every fit](numbers-weights.svg)

<details>
<summary>The figures the chart draws</summary>

| Level | For | `name` | `sibling` | `words` | `backs` | `values` | `lowers` |
|---|---|---|---|---|---|---|---|
| pooled | every field | 0.7995 | 0.7878 | 0.9828 | 1.032 | 1.2938 | -1 |
| group | `credential` | 0.8619 | 0.7878 | 0.9828 | 1.032 | 0.9224 | -1 |
| group | `financial` | 0.7828 | 0.7878 | 0.9828 | 1.032 | 1.2901 | -1 |
| group | `location` | 0.788 | 0.7878 | 0.9828 | 1.0327 | 1.2926 | -1 |
| group | `personal` | 0.7605 | 0.6691 | 0.9764 | 1.0647 | 1.3803 | -1 |
| entity | `biometric_data` | 0.7615 | 0.6691 | 0.9764 | 1.0647 | 1.3803 | -1 |
| entity | `card_security_code` | 0.7832 | 0.7878 | 0.9828 | 1.032 | 1.2901 | -1 |
| entity | `email_address` | 0.7003 | 0.6691 | 0.9764 | 1.0647 | 1.2316 | -1 |
| entity | `employment_status` | 0.7613 | 0.6691 | 0.9764 | 1.0647 | 1.3803 | -1 |
| entity | `gender` | 0.7761 | 0.6691 | 0.9896 | 1.0654 | 1.38 | -1 |
| entity | `health_insurance_number` | 0.7614 | 0.6691 | 0.9764 | 1.0647 | 1.3803 | -1 |
| entity | `mac_address` | 0.7582 | 0.6691 | 0.9764 | 1.0647 | 1.3783 | -1 |
| entity | `person_name` | 0.699 | 0.6213 | 0.9764 | 1.0647 | 1.3797 | -1 |
| entity | `phone_number` | 0.7475 | 0.6691 | 0.9764 | 1.0647 | 1.4632 | -1 |
| entity | `pin` | 0.8624 | 0.7878 | 0.9828 | 1.032 | 0.9224 | -1 |
| entity | `political_opinion` | 0.7606 | 0.6691 | 0.9764 | 1.0647 | 1.3803 | -1 |
| entity | `postal_address` | 0.7454 | 0.7878 | 0.9828 | 1.0327 | 1.3387 | -1 |
| entity | `postal_code` | 0.8224 | 0.7878 | 0.9828 | 1.0327 | 1.1817 | -1 |
| entity | `religion` | 0.7605 | 0.6691 | 0.9762 | 1.0647 | 1.3803 | -1 |
| entity | `us_ssn` | 0.7584 | 0.6691 | 0.9764 | 1.0647 | 1.3783 | -1 |

</details>
<!-- /generated:weights -->

A weight above 1 counts its kind for more than its face value and one below 1 for less. A lowering's weight is the one number no fit moves.

### Sets behind each weight

<!-- generated:weight-sets -->
| Level | For | Fitted on |
|---|---|---|
| pooled | every field | `nemotron-pii:fields-train`, `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `synthetic-fields:train`, `trl-gittables:fields-dev`, `uci:fields-dev` |
| group | `credential` | `nemotron-pii:fields-train`, `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `synthetic-fields:train`, `trl-gittables:fields-dev` |
| group | `financial` | `nemotron-pii:fields-train`, `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `synthetic-fields:train`, `trl-gittables:fields-dev` |
| group | `location` | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| group | `personal` | `nemotron-pii:fields-train`, `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `synthetic-fields:train`, `trl-gittables:fields-dev`, `uci:fields-dev` |
| entity | `biometric_data` | `nemotron-pii:fields-train` |
| entity | `card_security_code` | `nemotron-pii:fields-train` |
| entity | `email_address` | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| entity | `employment_status` | `nemotron-pii:fields-train` |
| entity | `gender` | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev`, `uci:fields-dev` |
| entity | `health_insurance_number` | `nemotron-pii:fields-train` |
| entity | `mac_address` | `nemotron-pii:fields-train`, `synthetic-fields:train` |
| entity | `person_name` | `schemapile:fields-train`, `trl-gittables:fields-dev` |
| entity | `phone_number` | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| entity | `pin` | `nemotron-pii:fields-train` |
| entity | `political_opinion` | `nemotron-pii:fields-train` |
| entity | `postal_address` | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| entity | `postal_code` | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| entity | `religion` | `nemotron-pii:fields-train`, `sotab-markup:fields-dev` |
| entity | `us_ssn` | `nemotron-pii:fields-train`, `sotab-markup:fields-dev`, `synthetic-fields:train` |
<!-- /generated:weight-sets -->

## Calibration curves

<!-- generated:curves -->
![Calibration curves: the precision a fused score reads, for every entity, group and the pool](numbers-curves.svg)

<details>
<summary>The sets each curve was fitted on</summary>

| Verdicts | Level | For | Knots | Fused score | Precision | Fitted on |
|---|---|---|---|---|---|---|
| ordinary | pooled | every field | 28 | 0.0073 to 2.0628 | 0 to 1 | `nemotron-pii:fields-train`, `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `synthetic-fields:train`, `trl-gittables:fields-dev`, `uci:fields-dev` |
| ordinary | group | `credential` | 8 | 0.1845 to 1.652 | 0 to 1 | `nemotron-pii:fields-train`, `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `synthetic-fields:train`, `trl-gittables:fields-dev` |
| ordinary | group | `financial` | 6 | 0.0091 to 1.9301 | 0 to 1 | `nemotron-pii:fields-train`, `schemapile:fields-train`, `sotab-markup:fields-dev`, `synthetic-fields:train`, `trl-gittables:fields-dev` |
| ordinary | group | `location` | 33 | 0.009 to 1.7419 | 0 to 1 | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| ordinary | group | `personal` | 25 | 0.0073 to 2.0628 | 0 to 1 | `nemotron-pii:fields-train`, `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `synthetic-fields:train`, `trl-gittables:fields-dev`, `uci:fields-dev` |
| ordinary | entity | `biometric_data` | 1 | 0.6854 to 0.6854 | 0.9886 to 0.9886 | `nemotron-pii:fields-train` |
| ordinary | entity | `compensation` | 2 | 0.0091 to 0.7045 | 0 to 0.5817 | `schemapile:fields-train`, `sotab-markup:fields-dev`, `trl-gittables:fields-dev` |
| ordinary | entity | `email_address` | 9 | 0.0099 to 1.6156 | 0 to 1 | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| ordinary | entity | `employment_status` | 1 | 0.6852 to 0.6852 | 0.995 to 0.995 | `nemotron-pii:fields-train` |
| ordinary | entity | `gender` | 4 | 0.0096 to 1.5891 | 0 to 1 | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev`, `uci:fields-dev` |
| ordinary | entity | `health_insurance_number` | 1 | 0.6853 to 0.6853 | 1 to 1 | `nemotron-pii:fields-train` |
| ordinary | entity | `iban` | 2 | 0.7045 to 1.9301 | 1 to 1 | `schemapile:fields-train`, `synthetic-fields:train` |
| ordinary | entity | `payment_card_number` | 5 | 0.0817 to 1.9301 | 0 to 1 | `nemotron-pii:fields-train`, `schemapile:fields-train`, `sotab-markup:fields-dev`, `synthetic-fields:train` |
| ordinary | entity | `person_name` | 7 | 0.2796 to 1.2506 | 0.1053 to 1 | `schemapile:fields-train`, `trl-gittables:fields-dev` |
| ordinary | entity | `phone_number` | 13 | 0.0073 to 2.0628 | 0 to 1 | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| ordinary | entity | `pin` | 1 | 0.345 to 0.345 | 0.9697 to 0.9697 | `nemotron-pii:fields-train` |
| ordinary | entity | `political_opinion` | 1 | 0.6845 to 0.6845 | 0.8333 to 0.8333 | `nemotron-pii:fields-train` |
| ordinary | entity | `postal_address` | 24 | 0.009 to 1.7419 | 0 to 1 | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| ordinary | entity | `postal_code` | 8 | 0.0095 to 1.6856 | 0.5 to 1 | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| ordinary | entity | `religion` | 3 | 0.0094 to 1.5631 | 0 to 1 | `nemotron-pii:fields-train`, `sotab-markup:fields-dev` |
| ordinary | entity | `secret` | 3 | 0.1845 to 0.7757 | 0 to 1 | `schemapile:fields-train`, `sotab-markup:fields-dev`, `sotab:fields-train`, `trl-gittables:fields-dev` |
| ordinary | entity | `us_ssn` | 6 | 0.0919 to 1.7852 | 0 to 0.9811 | `nemotron-pii:fields-train`, `synthetic-fields:train` |
| adjudicated | pooled | every field | 8 | 0.5797 to 2.09 | 0 to 1 | `disputed-fields:train`, `nemotron-pii:fields-train`, `sotab-markup:fields-dev`, `synthetic-fields:train` |
| adjudicated | group | `credential` | 5 | 0.7 to 1.5763 | 0 to 1 | `disputed-fields:train`, `nemotron-pii:fields-train`, `synthetic-fields:train` |
| adjudicated | group | `financial` | 1 | 1.4045 to 1.4045 | 0 to 0 | `disputed-fields:train` |
| adjudicated | group | `personal` | 6 | 0.5797 to 2.09 | 0 to 1 | `disputed-fields:train`, `nemotron-pii:fields-train`, `synthetic-fields:train` |
| adjudicated | entity | `credential` | 2 | 0.7 to 1.5763 | 0 to 1 | `disputed-fields:train`, `synthetic-fields:train` |
| adjudicated | entity | `email_address` | 1 | 1.6853 to 1.6853 | 1 to 1 | `disputed-fields:train` |
| adjudicated | entity | `iban` | 1 | 1.4045 to 1.4045 | 0 to 0 | `disputed-fields:train` |
| adjudicated | entity | `payment_card_number` | 1 | 1.4045 to 1.4045 | 0 to 0 | `disputed-fields:train` |
| adjudicated | entity | `secret` | 1 | 1.069 to 1.069 | 0 to 0 | `disputed-fields:train` |

</details>
<!-- /generated:curves -->

<!-- generated:knots -->
<details>
<summary>Every knot of every curve</summary>

| Verdicts | Level | For | Knots, as fused score -> precision |
|---|---|---|---|
| ordinary | pooled | every field | 0.0073 -> 0, 0.0094 -> 0, 0.0095 -> 0.1333, 0.0137 -> 0.1333, 0.0139 -> 0.25, 0.0228 -> 0.25, 0.0236 -> 0.375, 0.0315 -> 0.375, 0.0321 -> 0.427, 0.4039 -> 0.427, 0.4064 -> 0.6667, 0.4165 -> 0.6667, 0.417 -> 0.7867, 0.7045 -> 0.7867, 0.7049 -> 0.9394, 0.709 -> 0.9497, 0.9673 -> 0.9497, 0.968 -> 0.95, 0.9817 -> 0.95, 0.9844 -> 0.9531, 1.071 -> 0.9531, 1.0762 -> 0.9829, 1.39 -> 0.9829, 1.4044 -> 0.9998, 1.4177 -> 0.9998, 1.4532 -> 0.9999, 1.7852 -> 0.9999, 2.0628 -> 1 |
| ordinary | group | `credential` | 0.1845 -> 0, 0.3448 -> 0.0272, 0.4612 -> 0.0272, 0.7379 -> 0.0625, 0.7757 -> 0.9409, 0.8763 -> 0.9409, 1.5136 -> 1, 1.652 -> 1 |
| ordinary | group | `financial` | 0.0091 -> 0, 0.1226 -> 0, 0.7045 -> 0.6948, 0.7049 -> 0.9394, 0.7556 -> 1, 1.9301 -> 1 |
| ordinary | group | `location` | 0.009 -> 0, 0.0095 -> 0.1429, 0.017 -> 0.1429, 0.0189 -> 0.1667, 0.0228 -> 0.1667, 0.0236 -> 0.3636, 0.0315 -> 0.3636, 0.0321 -> 0.4925, 0.0824 -> 0.4925, 0.0834 -> 0.5, 0.1071 -> 0.5, 0.108 -> 0.5294, 0.1863 -> 0.5294, 0.189 -> 0.6122, 0.3151 -> 0.6122, 0.3173 -> 0.7, 0.4165 -> 0.7, 0.4177 -> 0.7143, 0.4801 -> 0.7143, 0.4819 -> 0.72, 0.5515 -> 0.72, 0.5517 -> 0.75, 0.6426 -> 0.75, 0.6576 -> 0.7632, 0.7023 -> 0.7632, 0.709 -> 0.9068, 0.9454 -> 0.9068, 0.9474 -> 0.9167, 1.0461 -> 0.9167, 1.0486 -> 0.9388, 1.071 -> 0.9388, 1.6856 -> 1, 1.7419 -> 1 |
| ordinary | group | `personal` | 0.0073 -> 0, 0.0131 -> 0, 0.0139 -> 0.44, 0.0616 -> 0.44, 0.0719 -> 0.4752, 0.2796 -> 0.4752, 0.2814 -> 0.6757, 0.4039 -> 0.6757, 0.4064 -> 0.8333, 0.4268 -> 0.8333, 0.439 -> 0.8971, 0.5282 -> 0.8971, 0.5284 -> 0.9314, 0.6845 -> 0.9314, 0.6851 -> 0.9793, 0.7273 -> 0.9793, 0.7316 -> 0.9808, 0.9853 -> 0.9808, 0.9953 -> 0.9849, 1.39 -> 0.9849, 1.4044 -> 0.9998, 1.4177 -> 0.9998, 1.4532 -> 0.9999, 1.7852 -> 0.9999, 2.0628 -> 1 |
| ordinary | entity | `biometric_data` | 0.6854 -> 0.9886 |
| ordinary | entity | `compensation` | 0.0091 -> 0, 0.7045 -> 0.5817 |
| ordinary | entity | `email_address` | 0.0099 -> 0, 0.1815 -> 0, 0.2463 -> 0.3333, 0.2687 -> 0.3333, 0.4926 -> 0.8947, 0.6303 -> 0.8947, 0.6569 -> 0.9745, 0.9853 -> 0.9745, 1.6156 -> 1 |
| ordinary | entity | `employment_status` | 0.6852 -> 0.995 |
| ordinary | entity | `gender` | 0.0096 -> 0, 0.1536 -> 0, 0.6985 -> 1, 1.5891 -> 1 |
| ordinary | entity | `health_insurance_number` | 0.6853 -> 1 |
| ordinary | entity | `iban` | 0.7045 -> 1, 1.9301 -> 1 |
| ordinary | entity | `payment_card_number` | 0.0817 -> 0, 0.1226 -> 0, 0.7045 -> 0.6942, 0.7556 -> 1, 1.9301 -> 1 |
| ordinary | entity | `person_name` | 0.2796 -> 0.1053, 0.4039 -> 0.1667, 0.5282 -> 0.5556, 0.6291 -> 0.9375, 0.7768 -> 0.9375, 0.8777 -> 1, 1.2506 -> 1 |
| ordinary | entity | `phone_number` | 0.0073 -> 0, 0.0139 -> 0.6897, 0.1219 -> 0.6897, 0.1264 -> 0.8462, 0.2743 -> 0.8462, 0.278 -> 0.9661, 0.4633 -> 0.9661, 0.471 -> 0.9792, 0.7243 -> 0.9792, 0.7316 -> 0.9903, 1.39 -> 0.9903, 1.4044 -> 1, 2.0628 -> 1 |
| ordinary | entity | `pin` | 0.345 -> 0.9697 |
| ordinary | entity | `political_opinion` | 0.6845 -> 0.8333 |
| ordinary | entity | `postal_address` | 0.009 -> 0, 0.0107 -> 0.0909, 0.0289 -> 0.0909, 0.0297 -> 0.3333, 0.0315 -> 0.3333, 0.0321 -> 0.3913, 0.0824 -> 0.3913, 0.0857 -> 0.4318, 0.1863 -> 0.4318, 0.189 -> 0.5833, 0.2677 -> 0.5833, 0.2829 -> 0.6, 0.2921 -> 0.6, 0.2945 -> 0.6667, 0.306 -> 0.6667, 0.3079 -> 0.7317, 0.4801 -> 0.7317, 0.4819 -> 0.7391, 0.5355 -> 0.7391, 0.5485 -> 0.7941, 0.6709 -> 0.7941, 0.6743 -> 0.941, 1.071 -> 0.941, 1.7419 -> 1 |
| ordinary | entity | `postal_code` | 0.0095 -> 0.5, 0.0189 -> 0.6429, 0.7023 -> 0.6429, 0.709 -> 0.7419, 0.9291 -> 0.7419, 0.932 -> 0.8913, 0.9454 -> 0.8913, 1.6856 -> 1 |
| ordinary | entity | `religion` | 0.0094 -> 0, 0.6845 -> 1, 1.5631 -> 1 |
| ordinary | entity | `secret` | 0.1845 -> 0, 0.369 -> 0, 0.7757 -> 1 |
| ordinary | entity | `us_ssn` | 0.0919 -> 0, 1.0501 -> 0, 1.1026 -> 0.9362, 1.4177 -> 0.9362, 1.6277 -> 0.9811, 1.7852 -> 0.9811 |
| adjudicated | pooled | every field | 0.5797 -> 0, 0.7 -> 0, 0.9142 -> 0.1934, 1.4045 -> 0.1934, 1.4757 -> 0.7778, 1.5302 -> 0.7778, 1.5763 -> 1, 2.09 -> 1 |
| adjudicated | group | `credential` | 0.7 -> 0, 1.069 -> 0, 1.4757 -> 0.7778, 1.5302 -> 0.7778, 1.5763 -> 1 |
| adjudicated | group | `financial` | 1.4045 -> 0 |
| adjudicated | group | `personal` | 0.5797 -> 0, 0.7 -> 0, 0.9748 -> 0.6538, 1.3845 -> 0.6538, 1.6853 -> 1, 2.09 -> 1 |
| adjudicated | entity | `credential` | 0.7 -> 0, 1.5763 -> 1 |
| adjudicated | entity | `email_address` | 1.6853 -> 1 |
| adjudicated | entity | `iban` | 1.4045 -> 0 |
| adjudicated | entity | `payment_card_number` | 1.4045 -> 0 |
| adjudicated | entity | `secret` | 1.069 -> 0 |

</details>
<!-- /generated:knots -->

`src/shtum/classify/calibration.toml` holds, for each entity, each top-level group and every field pooled, a curve of knots, each a fused score and the precision measured there. `scripts/calibrate.py` fits them: weighted isotonic regression on each training field's top candidate, its fused score paired with whether the candidate, counted as its nearest built-in entity, is the field's label. The regression makes precision never fall as the score rises. An entity or group with too few pairs gets no curve and reads the wider one.

Fitting uses the shipped weights, so the curves belong to the weights present when the script ran: weights fitted again mean calibration fitted again. Real columns drive the fit, each weighing one. A field of the synthetic sets counts where its candidate is an entity no real column is labelled with, and elsewhere only above the highest score the real columns reach on a curve they give enough pairs. Verdicts fused again with an adjudicator's recorded answers, the ones where the answer changed the verdict, are fitted apart with each field weighing one, and give the adjudicated curves.

A score is read off the line joining the two knots around it. Above the last knot it reads the last knot's precision. Below the first knot it reads the line from zero to that knot, or the next wider curve's reading where that is lower. A score below zero reads 0. Each panel of the chart draws one curve as it is read: a dot at each knot, the line a score is read off, and a dotted line at the verdict threshold. `scripts/calibrate.py` is run with `just calibrate`.

## Types of fields

`src/shtum/classify/kinds.toml` is kept by hand and is not fitted. It maps the type names a field carries to a kind, and says what a field of each kind may hold: a numeric, temporal, boolean or UUID field holds only what such a type can carry, so a boolean field has no phone number and a date field only a date of birth. A field with no type hint takes its kind from its values.

<!-- generated:kinds -->
| Kind | Type names that give it | Entities and groups it may hold |
|---|---|---|
| `boolean` | `bool`, `boolean`, `bit` | nothing but the categories below |
| `integer` | `bigint`, `bigserial`, `byte`, `int`, `int16`, `int2`, `int32`, `int4`, `int64`, `int8`, `integer`, `long`, `mediumint`, `serial`, `short`, `smallint`, `smallserial`, `tinyint`, `uint16`, `uint32`, `uint64`, `uint8` | `age`, `bank_account_number`, `card_security_code`, `compensation`, `date_of_birth`, `device_id`, `government_id`, `health_insurance_number`, `medical_record_number`, `payment_card_number`, `phone_number`, `pin`, `postal_code` |
| `decimal` | `decimal`, `double`, `double precision`, `float`, `float16`, `float32`, `float4`, `float64`, `float8`, `money`, `number`, `numeric`, `real`, `smallmoney` | `age`, `bank_account_number`, `card_security_code`, `compensation`, `date_of_birth`, `device_id`, `geo_coordinates`, `government_id`, `health_insurance_number`, `medical_record_number`, `payment_card_number`, `phone_number`, `pin`, `postal_code` |
| `temporal` | `date`, `datetime`, `datetime2`, `datetimeoffset`, `duration`, `interval`, `smalldatetime`, `time`, `time with time zone`, `time without time zone`, `timestamp`, `timestamp with time zone`, `timestamp without time zone`, `timestamptz`, `timetz` | `date_of_birth` |
| `uuid` | `uniqueidentifier`, `uuid` | `credential`, `online_identifier` |

A boolean field, or an integer field of at most 20 distinct values, may also hold `education_level`, `employment_status`, `gender`, `nationality`, `occupation`, `special_category`.
<!-- /generated:kinds -->

## Fixed numbers

The remaining numbers are written in the code and in the other shipped files. The tables below hold them: the named numbers that set a score, a threshold, a share, a length or a reach that the scanner, a detector, the adjudicator, the file reader or the command applies; the numbers in the shipped TOML files; the package's other files; the other named numbers, with every value of each named collection folded beneath them; and the numbers written inside functions. The sweep that chose the numbers marked as chosen from it is the one `scripts/adjudicate.py` prints: it replays a local model's recorded answers over the training splits of the evaluation and, by two-fold cross-validation with the adjudicated curves fitted on the other fold, prints for each setting of the dispute rule and each weight of an adjudicator's pick how many fields were asked and the micro precision and recall. The numbers were read off it and typed in.

<!-- generated:fixed -->
| Number | Value | How it was set | Where | What it does |
|---|---|---|---|---|
| Verdict threshold | `0.5` | set by hand | `_THRESHOLD` in `classify/__init__.py` | A candidate is a verdict only when its calibrated score reaches this. |
| NER threads per worker | `4` | set by hand | `_NER_THREADS` in `cli/_setup.py` | With `ner` in the config, each worker's model runs this many threads unless `OMP_NUM_THREADS` is already set, and `shtum scan` reads one file at once per this many usable CPUs when `--workers` is not given. |
| NER memory per worker | `4294967296` | set by hand | `_NER_WORKER_MEMORY` in `cli/_setup.py` | With `ner` in the config, each worker's model is counted as this many bytes, and `shtum scan` reads no more files at once than the memory available holds when `--workers` is not given. |
| Command threshold | `0.5` | set by hand | `_THRESHOLD` in `cli/__init__.py` | `shtum scan` counts an item at or above this when neither `--threshold` nor the config's `threshold` is given. |
| Binary probe | `8192` | set by hand | `_BINARY_PROBE` in `readers/__init__.py` | A file or archive member that no format reader takes and that is not a notebook is read as text only when it decodes as UTF-8 and has no NUL character among its first this many characters. |
| Excerpt share | `4` | set by hand | `_EXCERPT_DIVISOR` in `cli/_masking.py` | An excerpt shows at most one in this many of a value's characters. |
| Group majority | `0.5` | set by hand | `_MAJORITY` in `classify/__init__.py` | A group is a candidate when the entities under it hold more than this share of the field's distinct values; an entity the field's name names stays above a group it belongs to when it holds more than this share of the group's values. |
| Group dominance | `0.8` | set by hand | `_DOMINANT` in `classify/__init__.py` | A group is a candidate only when no entity or group directly under it holds this share or more of the values the group holds. |
| Backing | `0.5` | set by hand | `_BACKING` in `classify/__init__.py` | A value-word signal scoring this or less counts as backing a name; a higher one counts as words that name the entity themselves. |
| Decimal places | `4` | set by hand | `_PLACES` in `classify/__init__.py` | Contributions and fused scores are rounded to this many places, the places calibration knots are fitted at. |
| Dispute: name | `0.4` | chosen from the adjudication sweep over the training splits and typed in | `_NAMED` in `classify/__init__.py` | A field is disputed when its strongest signal from a field detector scores at least this and its values name an unrelated entity. |
| Dispute: values | `0.3` | chosen from the adjudication sweep over the training splits and typed in | `_VALUED` in `classify/__init__.py` | ...and the values' strongest evidence is at least this. |
| Dispute: rival | `0.3` | chosen from the adjudication sweep over the training splits and typed in | `_RIVAL` in `classify/__init__.py` | A field is also disputed when the top candidate and the next unrelated one are close and the lower scores at least this. |
| Dispute: margin | `0.1` | chosen from the adjudication sweep over the training splits and typed in | `_MARGIN` in `classify/__init__.py` | ...and the two are within this of each other. |
| Adjudicator's pick | `0.7` | chosen from the adjudication sweep over the training splits and typed in | `_CHOSEN` in `classify/__init__.py` | An adjudicator's pick adds this to the picked candidate's fused score. |
| Covered by a pick | `-0.5` | set by hand | `_COVERED` in `scanner/_adjudication.py` | An entity or group under a picked group has its fused score multiplied by one plus this, so the pick halves it. |
| Validated | `0.95` | set by hand | `VALIDATED` in `detectors/_tiers.py` | The score of a finding a checksum, a numbering plan or a decoded structure proves. |
| Structural | `0.8` | set by hand | `STRUCTURAL` in `detectors/_tiers.py` | The score of a finding only its grammar or structure supports. |
| Pattern | `0.5` | set by hand | `PATTERN` in `detectors/_tiers.py` | The score of a finding a pattern alone supports. |
| Pack rule: strong | `0.9` | set by hand | `SCORES` in `detectors/packs/_pack.py` | The signal a pack rule of tier `strong` gives its entity, and the signal of values drawn mostly from a word list that names its entity on its own. |
| Pack rule: weak | `0.4` | set by hand | `SCORES` in `detectors/packs/_pack.py` | The signal a rule of tier `weak` gives. |
| Pack rule: lowers | `-0.9` | set by hand | `SCORES` in `detectors/packs/_pack.py` | The signal a rule of tier `lowers` gives against its entity, and the signal a rule of any tier gives against it when a word of its `not_after` precedes the name or, with no word before the name, a word of its `not_in_table` names the table. |
| Sibling | `0.2` | set by hand | `_SIBLING_SCORE` in `detectors/names/__init__.py` | The signal a sibling's name, a value list that only backs a name, or a numeric range gives an entity the field's own name already signals. |
| Value words | `0.5` | set by hand | `MOSTLY` in `detectors/packs/_pack.py` | A word list names its entity, or only backs a name, when more than this share of a field's distinct values lie within it, and a numeric range backs a name when more than this share of the field's distinct numbers carry the range's decimals. |
| Shortest token text | `20` | set by hand | `_SHORT` in `detectors/_tokenizer/__init__.py` | A text under this many bytes has its line breaks removed before its bytes per token are measured. |
| Glued word piece | `2` | set by hand | `_MIN_PIECE` in `detectors/names/__init__.py` | Each part a glued or compound name word splits into has at least this many characters. |
| Compound word tail | `3` | set by hand | `_MIN_TAIL` in `detectors/names/__init__.py` | A word split off the end of a compound name word has at least this many characters. |
| Remembered values | `4` | set by hand | `_MEMOIZED_VALUES` in `detectors/names/__init__.py` | A field with more than this many values has its value signals read again each time rather than remembered. |
| Case-change lookahead | `2` | set by hand | `_LOOKAHEAD` in `detectors/packs/_words.py` | A capital after a capital starts a new word of a name only when the next this many characters are lower-case letters. |
| Rule confidence: high | `0.9` | set by hand | `CONFIDENCE` in `detectors/rules/__init__.py` | The score of a rule match whose filter program sets its confidence to `high`; a match whose program sets none scores the rule's own score from the corpus. |
| Rule confidence: medium | `0.7` | set by hand | `CONFIDENCE` in `detectors/rules/__init__.py` | The score a filter program's `medium` confidence gives. |
| Rule confidence: low | `0.5` | set by hand | `CONFIDENCE` in `detectors/rules/__init__.py` | The score a filter program's `low` confidence gives. |
| Rule specificity | `100` | set by hand | `SPECIFICITY` in `detectors/rules/__init__.py` | The specificity of a rule the corpus gives none; a match inside a match of a rule more specific than its own is dropped. |
| Filter: joined text | `20` | set by hand | `_JOINED_BELOW` in `detectors/rules/_filter_functions.py` | `failsTokenEfficiency` removes the line breaks of a secret under this many bytes before it measures it. |
| Filter: long word | `5` | set by hand | `_LONG_WORD` in `detectors/rules/_filter_functions.py` | `failsTokenEfficiency` is true for a secret that holds a dictionary word of at least this many characters. |
| Filter: short secret | `12` | set by hand | `_SHORT_BELOW` in `detectors/rules/_filter_functions.py` | A secret under this many bytes that holds a dictionary word of at least the short word length is held to the short ratio below. |
| Filter: short word | `4` | set by hand | `_SHORT_WORD` in `detectors/rules/_filter_functions.py` | The length of the dictionary word that holds a short secret to the short ratio. |
| Filter: short ratio | `2.1` | set by hand | `_SHORT_RATIO` in `detectors/rules/_filter_functions.py` | `failsTokenEfficiency` is true for a short secret that has at least this many bytes per `cl100k_base` token. |
| Filter: ratio | `2.5` | set by hand | `_RATIO` in `detectors/rules/_filter_functions.py` | `failsTokenEfficiency` is true for any other secret that has at least this many bytes per `cl100k_base` token. |
| Random-looking run | `0.4` | set by hand | `_RANDOM` in `detectors/randomness.py` | The score of a random-looking run that is not hex. |
| Hex run | `0.2` | set by hand | `_HEX` in `detectors/randomness.py` | The score of a run of hex digits, which a digest and a secret share. |
| Bytes per token | `2.1` | set by hand | `_MAX_RATIO` in `detectors/randomness.py` | A run is random-looking only when `cl100k_base` needs a token for fewer than this many of its bytes. |
| Digits | `0.5` | set by hand | `_MAX_DIGITS` in `detectors/randomness.py` | ...and under this share of it is digits. |
| Entropy margin | `0.8` | set by hand | `_ENTROPY_MARGIN` in `detectors/randomness.py` | ...and its entropy is no more than this many bits below that of a random string of its length over the alphabet below. |
| Random alphabet | `62` | set by hand | `_ALPHABET` in `detectors/randomness.py` | The number of symbols the entropy of a random string of a candidate's length is measured over. |
| Base64 block | `4` | set by hand | `_BASE64_BLOCK` in `detectors/randomness.py` | A stretch of a path-like run is judged whole as one base64 value only when its length is a multiple of this. |
| Declaring context | `64` | set by hand | `_DECLARING` in `detectors/randomness.py` | A candidate is never flagged when the text at most this many characters before it declares it a digest or an SSH key. |
| Identifier time ahead | `31536000` | set by hand | `_YEAR` in `detectors/randomness.py` | An identifier's embedded time is plausible up to this many seconds after now. |
| Earliest KSUID | `1483228800` | set by hand | `_KSUID_EARLIEST` in `detectors/randomness.py` | ...and a KSUID's from this time on, in seconds since 1970. |
| Earliest ULID | `1262304000000` | set by hand | `_ULID_EARLIEST` in `detectors/randomness.py` | ...a ULID's from this time on, in milliseconds since 1970. |
| Earliest ObjectId | `1230768000` | set by hand | `_OBJECTID_EARLIEST` in `detectors/randomness.py` | ...and an ObjectId's from this time on, in seconds since 1970; a plausible time makes the candidate an identifier, never flagged. |
| Readable word head | `3` | set by hand | `_WORD_HEAD` in `detectors/randomness.py` | A word inside a candidate reads as a word only when its first part has at least this many characters; a dashed group is a token only when its groups are at least this long. |
| Readable word ratio | `3` | set by hand | `_WORD_RATIO` in `detectors/randomness.py` | ...and `cl100k_base` reads that part as one token, or needs a token for more than this many of its bytes. |
| Dashed groups | `3` | set by hand | `_DASHED_PARTS` in `detectors/randomness.py` | A run split at `-`, `_` and `.` into at least this many groups of one length is a token rather than words when enough of them are unreadable... |
| Unreadable groups | `0.5` | set by hand | `_UNREADABLE_SHARE` in `detectors/randomness.py` | ...and at least this share of the groups unreadable. |
| Letters of decoded text | `0.6` | set by hand | `_TEXT_LETTERS` in `detectors/randomness.py` | Base64 decoding to text with at least this share of letters, outside spaces, is plain text and never flagged... |
| Words of decoded text | `2` | set by hand | `_TEXT_WORDS` in `detectors/randomness.py` | ...and in at least this many words. |
| Shortest run | `16` | set by hand | `_MIN_LENGTH` in `detectors/randomness.py` | The fewest characters a random-looking candidate has. |
| Longest run | `512` | set by hand | `_MAX_LENGTH` in `detectors/randomness.py` | The most characters a random-looking candidate has. |
| Open key block | `40` | set by hand | `_PEM_MIN_BASE64` in `detectors/credentials.py` | A private key block with no closing line is reported only when its body holds at least this many base64 characters. |
| DER depth | `16` | set by hand | `_DER_DEPTH` in `detectors/credentials.py` | A private key's DER structure is read at most this many levels deep; a deeper one fails the key's structure check. |
| DER length bytes | `4` | set by hand | `_LENGTH_OCTETS` in `detectors/credentials.py` | A DER length written in long form takes at most this many bytes; a longer one fails the key's structure check. |
| URI user part reach | `256` | set by hand | `_USERINFO_WIDTH` in `detectors/formats/_emails.py` | An at sign is a URI's user part, not an email address, when a `://` with no break before the local part lies within this many characters of it. |
| Decoding depth | `5` | set by hand | `DEPTH` in `detectors/_decoding.py` | Encoded text is decoded and scanned again at most this many encodings deep. |
| Shortest base64 run | `12` | set by hand | `_BASE64_RUN` in `detectors/_decoding.py` | A run of base64 characters is decoded only when it has at least this many. |
| Shortest hex run | `16` | set by hand | `_HEX_RUN` in `detectors/_decoding.py` | A run of hex digits is decoded only when it has at least this many. |
| Shortest decoded text | `6` | set by hand | `_MIN_DECODED` in `detectors/_decoding.py` | Base64 or hex decoded text is scanned again only when it has at least this many characters... |
| Printable decoded text | `0.95` | set by hand | `_PRINTABLE` in `detectors/_decoding.py` | ...and at least this share of them print or are line breaks and tabs. |
| Sibling reach in text | `32` | set by hand | `_BLOCK_REACH` in `scanner/_keyed.py` | A name attached to a value in text takes as siblings at most this many names of its block on each side. |
| Inline pair value | `60` | set by hand | `_MID_LINE` in `scanner/_pairs.py` | A `key: value` pair inside a line is read only when its value has at most this many characters. |
| Object key reach | `256` | set by hand | `_KEY_WINDOW` in `scanner/_pairs.py` | The key naming a JSON object, which gives the pairs inside it their parent path, is looked for at most this many characters before its opening brace. |
| Private key length | `40` | set by hand | `_KEY_MATERIAL` in `scanner/_plausible.py` | A value named as a private key is plausible when it holds `-----BEGIN`, or has at least this many characters, no space and no more characters than the plausibility check allows a secret. |
| Plausible value: longest, for an entity with no shape of its own | `120` | set by hand | `_ANYTHING_MAX` in `scanner/_plausible.py` | A value named as an entity with no plausibility shape of its own, nor on any ancestor's, such as an employee number, a marital status or a card security code, is plausible only when it has at most this many characters. |
| Plausible name: words | `5` | set by hand | `_PERSON_WORDS_MAX` in `scanner/_plausible.py` | A value named as a person's name is plausible only when it has at most this many words... |
| Plausible name: length | `60` | set by hand | `_PERSON_MAX` in `scanner/_plausible.py` | ...and at most this many characters. |
| Plausible date of birth | `40` | set by hand | `_DATE_MAX` in `scanner/_plausible.py` | A value named as a date of birth is plausible only when it has at most this many characters and holds a date or a year. |
| Plausible age | `130` | set by hand | `_AGE_MAX` in `scanner/_plausible.py` | A value named as an age is plausible only when its first word is a whole number of at most this. |
| Plausible username | `64` | set by hand | `_HANDLE_MAX` in `scanner/_plausible.py` | A value named as a username or an online identifier is plausible only when it has at most this many characters, no space and a letter. |
| Plausible password: shortest | `4` | set by hand | `_PASSPHRASE_MIN` in `scanner/_plausible.py` | A value named as a password is plausible only when it has at least this many characters... |
| Plausible password: longest | `256` | set by hand | `_PASSPHRASE_MAX` in `scanner/_plausible.py` | ...and at most this many. |
| Plausible PIN: shortest | `4` | set by hand | `_PIN_MIN` in `scanner/_plausible.py` | A value named as a PIN is plausible only when it is digits only, with at least this many... |
| Plausible PIN: longest | `8` | set by hand | `_PIN_MAX` in `scanner/_plausible.py` | ...and at most this many. |
| Plausible secret: shortest | `8` | set by hand | `_SECRET_MIN` in `scanner/_plausible.py` | A value named as a credential is plausible only when it has no space and at least this many characters... |
| Plausible secret: longest | `4096` | set by hand | `_SECRET_MAX` in `scanner/_plausible.py` | ...and at most this many. A value named as a private key passes the same check once it has at least the private key length. |
| Plausible number: shortest | `4` | set by hand | `_NUMBERED_MIN` in `scanner/_plausible.py` | A value named as a government id, a payment card number or a bank account number is plausible only when it has at least this many characters... |
| Plausible number: longest | `40` | set by hand | `_NUMBERED_MAX` in `scanner/_plausible.py` | ...at most this many... |
| Plausible number: digits | `4` | set by hand | `_NUMBERED_DIGITS` in `scanner/_plausible.py` | ...and at least this many digits. |
| Plausible postal code: shortest | `3` | set by hand | `_POSTAL_CODE_MIN` in `scanner/_plausible.py` | A value named as a postal code is plausible only when it has at least this many characters... |
| Plausible postal code: longest | `12` | set by hand | `_POSTAL_CODE_MAX` in `scanner/_plausible.py` | ...at most this many... |
| Plausible postal code: digits | `2` | set by hand | `_POSTAL_CODE_DIGITS` in `scanner/_plausible.py` | ...and at least this many digits. |
| Plausible address: shortest | `5` | set by hand | `_ADDRESS_MIN` in `scanner/_plausible.py` | A value named as a postal address is plausible only when it has at least this many characters... |
| Plausible address: longest | `200` | set by hand | `_ADDRESS_MAX` in `scanner/_plausible.py` | ...at most this many... |
| Plausible address: words | `2` | set by hand | `_ADDRESS_WORDS` in `scanner/_plausible.py` | ...a digit and at least this many words. |
| Plausible phone number | `7` | set by hand | `_PHONE_DIGITS` in `scanner/_plausible.py` | A value named as a phone number is plausible only when it holds at least this many digits and nothing but digits and ` +-().x/`. |
| Plausible gender or nationality | `40` | set by hand | `_WORD_MAX` in `scanner/_plausible.py` | A value named as a gender or a nationality is plausible only when it has at most this many characters and a word that starts with a letter. |
| Plausible category or employment | `200` | set by hand | `_TEXT_MAX` in `scanner/_plausible.py` | A value named as a special category, an employment or an education level is plausible only when it has at most this many characters and a word that starts with a letter. |
| Context before a national id | `32` | set by hand | `_CONTEXT_REACH` in `detectors/formats/_national_ids.py` | A national id written in a form that is not distinctive is found only when a word naming it appears within this many characters before it. |
| National phone run | `12` | set by hand | `_RUN_MIN` in `detectors/formats/_phones.py` | A run of digits and separators is read as a national phone number only when it has at least this many characters... |
| National phone digits: fewest | `10` | set by hand | `_DIGITS_MIN` in `detectors/formats/_phones.py` | ...and a number cut from it has at least this many digits... |
| National phone digits: most | `15` | set by hand | `_DIGITS_MAX` in `detectors/formats/_phones.py` | ...and at most this many. |
| Card number run | `13` | set by hand | `_CARD_RUN_MIN` in `detectors/formats/_payments.py` | A run of digits and separators is read as a card number only when it has at least this many characters. |
| Card number group: fewest | `3` | set by hand | `_CARD_GROUP_MIN` in `detectors/formats/_payments.py` | A card number written in groups has at least this many digits in each group... |
| Card number group: most | `6` | set by hand | `_CARD_GROUP_MAX` in `detectors/formats/_payments.py` | ...and at most this many. |
| Lone given name | `0.3` | set by hand | `_LONE` in `detectors/people/__init__.py` | The score of a given name that is the whole value; a name of two words up to the longest name below scores as a pattern does. |
| Carriers of a lone name | `100` | set by hand | `_LONE_MIN_CARRIERS` in `detectors/people/__init__.py` | A lone given name is a finding only when at least this many people carry it. |
| Longest name | `4` | set by hand | `_MAX_WORDS` in `detectors/people/__init__.py` | A name holds at most this many words. |
| Longest value read as a name | `100` | set by hand | `_WHOLE_VALUE_MAX` in `detectors/people/__init__.py` | A value longer than this many characters once its surrounding space is stripped is not read as one whole name; only the full names inside it are read. |
| Kingfisher confidence: high | `0.9` | set by hand | `_SCORES` in `extras/kingfisher.py` | The score of a Kingfisher finding of `high` confidence. |
| Kingfisher confidence: medium | `0.7` | set by hand | `_SCORES` in `extras/kingfisher.py` | The score of a Kingfisher finding of `medium` confidence. |
| Kingfisher confidence: low | `0.5` | set by hand | `_SCORES` in `extras/kingfisher.py` | The score of a Kingfisher finding of `low` confidence. |
| Local model value length | `80` | set by hand | `_VALUE_CHARACTERS` in `extras/llm.py` | Each value sent to the local model is cut to this many characters. |
| Local model siblings | `40` | set by hand | `_SIBLINGS` in `extras/llm.py` | At most this many siblings' names are sent to the local model with a field. |
| Local model fields | `50` | set by hand | `_LIMIT` in `extras/llm.py` | The most fields a local model is asked about in one `classify` call when `limit` is not given. |
| Local model values | `10` | set by hand | `_VALUES` in `extras/llm.py` | The most distinct values of a field sent to the local model when `values` is not given. |
| Local model timeout | `60` | set by hand | `_TIMEOUT` in `extras/llm.py` | The seconds a request to the local model may take when `timeout` is not given. |
| Local model answer | `32` | set by hand | `_MAX_TOKENS` in `extras/llm.py` | The most tokens the local model may answer with. |
| NER window | `300` | set by hand | `_WINDOW` in `extras/ner/__init__.py` | The model reads a value in windows of this many words and punctuation marks. |
| NER stride | `250` | set by hand | `_STRIDE` in `extras/ner/__init__.py` | Each window starts this many words after the one before, so neighbouring windows overlap. |
| NER batch | `16` | set by hand | `_BATCH` in `extras/ner/__init__.py` | The windows the model reads at a time when `batch_size` is not given. |
<!-- /generated:fixed -->

### Numbers in the shipped data files

These sit in the shipped TOML files other than the two fitted ones: the default model's file sizes, the hand-kept file's category limit and numeric ranges, the person-name lists' provenance, and the vendored rule file's scores, entropy floors, token ratios and specificities. The keys of a file's repeated tables read `[]`.

<!-- generated:data -->
| Number | Values | How it was set | Where | What it does |
|---|---|---|---|---|
| NER confidence floor | `0.5` | set by hand | `model.threshold` in `extras/ner.toml` | A model finding scores the model's confidence and is reported only when that is above this. |
| NER file sizes | `86, 970, 1912, 3290, 2464616, 8649571, 1782000995` | written by the script that fetched the file | `files[].size` in `extras/ner.toml` | The size in bytes of each file of the default model, which the fetch checks. |
| Coded categories | `20` | hand-kept file | `categories.codes` in `classify/kinds.toml` | A boolean field, or an integer field of at most this many distinct values, may hold a category its name names. |
| Numeric ranges: lowest | `-180, 0` | hand-kept file | `ranges[].low` in `detectors/packs/en.toml` | The lowest number a range of the language pack allows: one range for geo coordinates, one for age. |
| Numeric ranges: highest | `120, 180` | hand-kept file | `ranges[].high` in `detectors/packs/en.toml` | The highest number a range allows. |
| Numeric ranges: decimals | `0, 4` | hand-kept file | `ranges[].decimals` in `detectors/packs/en.toml` | The decimals a number of the range's entity carries, which backs a name when more than the value-words share of a field's numbers carry them. |
| Carriers of a listed name | `10` | written by the script that fetched the file | `min_carriers` in `detectors/people/source.toml` | A name is on the person-name lists only when at least this many people with a Wikidata entry carry it. |
| Given names listed | `31263` | written by the script that fetched the file | `given_names` in `detectors/people/source.toml` | How many given names the list holds when it was fetched. |
| Family names listed | `84912` | written by the script that fetched the file | `family_names` in `detectors/people/source.toml` | How many family names the list holds when it was fetched. |
| Tokenizer ranks | `100256` | written by the script that fetched the file | `tokens` in `detectors/_tokenizer/source.toml` | How many tokens the vendored `cl100k_base` ranks hold. |
| Rule score | `0.5 x2, 0.7 x53, 0.9 x353` | taken from the vendored rule file | `rules[].score` in `detectors/rules/corpus/rules.toml` | The score of a match of the rule, when its filter program sets no confidence. |
| Rule entropy floor | `1, 2 x34, 2.75 x2, 2.8, 3 x92, 3.2 x4, 3.3 x21, 3.4 x2, 3.5 x174, 3.8, 4 x32, 4.5` | taken from the vendored rule file | `rules[].min_entropy` in `detectors/rules/corpus/rules.toml` | A match is kept only when its secret's entropy, in bits per byte, reaches this, or passes it for a rule whose `min_entropy_exclusive` is true. |
| Rule token ratio | `2.5 x111` | taken from the vendored rule file | `rules[].max_token_ratio` in `detectors/rules/corpus/rules.toml` | A match is kept only when its secret has fewer than this many bytes per `cl100k_base` token. |
| Rule secret group | `2, 3` | taken from the vendored rule file | `rules[].secret_group` in `detectors/rules/corpus/rules.toml` | The capture group of the rule's pattern that holds the secret. |
| Rule specificity | `0, 20, 50, 110` | taken from the vendored rule file | `rules[].specificity` in `detectors/rules/corpus/rules.toml` | The specificity the rule gives itself; a match inside a match of a rule more specific than its own is dropped. |
<!-- /generated:data -->

### The package's other files

These are the shipped files that are neither Python nor TOML. A file holding numbers is listed with their count and range.

<!-- generated:files -->
| File | Numbers it holds | How they were set | What it holds |
|---|---|---|---|
| `py.typed` | none | - | The marker that the package ships type hints |
| `detectors/_tokenizer/LICENSE` | `1 value, 2022` | written in the licence by its licensor | The licence of the vendored tokenizer ranks, with its copyright year |
| `detectors/rules/corpus/LICENSE` | `1 value, 2026` | written in the licence by its licensor | The licence of the vendored rule file and word list, with its copyright year |
| `detectors/rules/corpus/words.txt.gz` | none | - | The dictionary words the token-efficiency filter looks for, one per line |
| `detectors/people/family.txt.gz` | none | - | The family names a name may end with, one per line |
| `detectors/people/given.tsv.gz` | `31263 values, 10 to 146624` | written by the script that fetched the file | Each given name with the number of people with a Wikidata entry carrying it; a lone given name is a finding only when that number reaches the carriers of a lone name |
| `detectors/_tokenizer/cl100k_base.bin.gz` | `100256 values, 1 to 128` | written by the script that fetched the file | `cl100k_base`'s byte sequences in the order of their ranks, each after a byte giving its length; the ranks set how many tokens a text takes |
<!-- /generated:files -->

### Other named numbers

These restate what a format or a standard defines, limit the input a scan accepts or the work a precheck or a download does, size a cache, mark bytes inside the scanner, shape the output, name an operating system's error codes, or weigh a `Weights()` built with no weights.

<!-- generated:bounds -->
| Constant | Value | How it was set | What it is |
|---|---|---|---|
| `CLEAN` in `cli/_exit.py` | `0` | set by hand | The exit code of a run where nothing counts and no problem was reported |
| `FOUND` in `cli/_exit.py` | `1` | set by hand | The exit code of a run where an item counts and no problem was reported |
| `FAILED` in `cli/_exit.py` | `2` | set by hand | The exit code of a run that failed |
| `_EXCERPT` in `cli/_masking.py` | `4` | set by hand | The most characters an excerpt shows before its length |
| `_KIB` in `cli/_memory.py` | `1024` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The bytes in a kibibyte, the unit `/proc/meminfo` reports memory in |
| `_REDRAW_SECONDS` in `cli/_progress.py` | `0.1` | set by hand | The fewest seconds between two redraws of the progress bar; it redraws when a file finishes |
| `_INDENT` in `cli/_sarif.py` | `2` | set by hand | The spaces each level of the SARIF output is indented by |
| `_EXCERPT` in `detectors/rules/_filter_syntax.py` | `20` | set by hand | The characters of a filter program an error about an unreadable one shows |
| `MAX_MEMBER` in `readers/__init__.py` | `268435456` | set by hand | The largest archive member read, in bytes; a larger one is refused |
| `MAX_ARCHIVE` in `readers/__init__.py` | `1073741824` | set by hand | The most bytes an archive's members decompress to; a larger archive is refused |
| `MAX_DEPTH` in `readers/__init__.py` | `3` | set by hand | The deepest archives nest; a deeper one is refused |
| `MAX_MEMBERS` in `readers/__init__.py` | `100000` | set by hand | The most file members an archive holds; one with more is refused |
| `_FIELD_LIMIT` in `readers/_formats.py` | `2147483647` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The most characters a CSV or TSV field may hold: the largest signed 32-bit integer; a longer field fails the read |
| `_BODY` in `detectors/_checks.py` | `30` | as the format, standard or issuer defines it | The length of a checksummed token's body, as its format defines it |
| `_CHECKSUM` in `detectors/_checks.py` | `6` | as the format, standard or issuer defines it | The length of the checksum such a token ends in |
| `_MACAROON_VERSION` in `detectors/_checks.py` | `2` | as the format, standard or issuer defines it | The macaroon version a PyPI token encodes |
| `_LOCATION` in `detectors/_checks.py` | `1` | as the format, standard or issuer defines it | A macaroon field's tag, as the format defines it |
| `_IDENTIFIER` in `detectors/_checks.py` | `2` | as the format, standard or issuer defines it | A macaroon field's tag, as the format defines it |
| `_VERIFICATION` in `detectors/_checks.py` | `4` | as the format, standard or issuer defines it | A macaroon field's tag, as the format defines it |
| `_SIGNATURE` in `detectors/_checks.py` | `6` | as the format, standard or issuer defines it | A macaroon field's tag, as the format defines it |
| `_SIGNATURE_SIZE` in `detectors/_checks.py` | `32` | as the format, standard or issuer defines it | The length of a macaroon's signature, as the format defines it |
| `_PESEL_CENTURIES` in `detectors/_identifiers.py` | `5 entries` | as the format, standard or issuer defines it | The century a Polish PESEL's month offset encodes, as the format defines it |
| `_IBAN_LENGTHS` in `detectors/formats/_payments.py` | `86 entries` | as the format, standard or issuer defines it | Each country's IBAN length, as the standard defines it |
| `_LOCAL_PART_WIDTH` in `detectors/formats/_emails.py` | `64` | as the format, standard or issuer defines it | The longest local part an email address has, as the standard defines it |
| `_BMP` in `detectors/formats/_emails.py` | `65536` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The first code point outside Unicode's basic plane |
| `_BMP` in `detectors/people/__init__.py` | `65536` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The first code point outside Unicode's basic plane |
| `_GEORGIAN` in `detectors/people/__init__.py` | `4304 to 4351` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The Georgian code points written without capitals, `U+10D0` to `U+10FF` |
| `_KSUID_EPOCH` in `detectors/randomness.py` | `1400000000` | as the format, standard or issuer defines it | The epoch a KSUID counts from, as the format defines it |
| `_MEMBER` in `detectors/_runs.py` | `1` | set by hand | The byte that marks a character of a run in the copy a scan skips through |
| `_OPENINGS` in `detectors/_syntax.py` | `64` | set by hand | The most openings a pattern's precheck lists |
| `_OPENING_WIDTH` in `detectors/_syntax.py` | `8` | set by hand | The longest opening a pattern's precheck lists |
| `_LINES_APART` in `detectors/formats/_text.py` | `256` | set by hand | The most characters between two lines a precheck keeps for them to be merged into one span to scan |
| `_CHUNK` in `extras/ner/__main__.py` | `1048576` | set by hand | The bytes the model download and the checksum of its files read at a time |
| `_UNIT` in `classify/weights.py` | `6 entries` | set by hand | The weights of a `Weights()` built with none, not the shipped ones |
| `_REMEMBERED` in `detectors/_decoding.py` | `16384` | set by hand | A cache size |
| `_REMEMBERED` in `detectors/randomness.py` | `16384` | set by hand | A cache size |
| `_REMEMBERED` in `scanner/_pairs.py` | `16384` | set by hand | A cache size |
| `_REMEMBERED_NAMES` in `detectors/names/__init__.py` | `65536` | set by hand | A cache size |
| `_ABSENT_ON_WINDOWS` in `cli/_paths.py` | `3 entries` | as the format, standard or issuer defines it | The Windows error codes that mean a path is absent |
| `_NIR_NO_MONTH` in `detectors/_identifiers.py` | `8 entries` | as the format, standard or issuer defines it | The month digits a French NIR may not hold, as the format defines it |
| `_TFN_WEIGHTS` in `detectors/_identifiers.py` | `2 entries` | as the format, standard or issuer defines it | The check weights of an Australian tax file number, by its length, as the format defines them |
| `_VERHOEFF_STEP` in `detectors/_identifiers.py` | `10 entries` | as the format, standard or issuer defines it | The permutation of the Verhoeff check digit algorithm |
| `_PGP_SECRET_KEY_TAGS` in `detectors/credentials.py` | `2 entries` | as the format, standard or issuer defines it | The OpenPGP packet tags of a secret key, as the format defines them |
| `_REMEMBERED` in `detectors/_tokenizer/__init__.py` | `65536` | set by hand | A cache size |
| `_HETU_CENTURIES` in `detectors/_identifiers.py` | `13 entries` | as the format, standard or issuer defines it | The century each separator of a Finnish personal identity code encodes, as the format defines it |
| `_CF_ODD` in `detectors/_identifiers.py` | `36 entries` | as the format, standard or issuer defines it | The value of each character in an odd position of an Italian codice fiscale, as the format defines it |
| `_VERHOEFF_PRODUCT` in `detectors/_identifiers.py` | `10 entries` | as the format, standard or issuer defines it | The multiplication table of the dihedral group the Verhoeff check digit algorithm computes in |
| `_CARD_NETWORKS` in `detectors/formats/_payments.py` | `9 entries` | as the format, standard or issuer defines it | Each card network's number prefixes and lengths, as the network defines them |
| `_CLASSES` in `detectors/formats/_text.py` | `256 entries` | set by hand | The table that reads every digit as `0` and every capital as `A` in the copy of an ASCII text a precheck matches |
| `_WIDE_CLASSES` in `detectors/formats/_text.py` | `256 entries` | set by hand | The same table for a text past ASCII, where `?`, which stands for a character past U+00FF, also reads as a digit |
| `_HEX_CLASSES` in `detectors/formats/_text.py` | `256 entries` | set by hand | The table that reads every hex digit as `h` and a hyphen as `:` in the copy a precheck matches |
| `_WIDE` in `extras/kingfisher.py` | `4 entries` | as the format, standard or issuer defines it | The bytes per character of each wide encoding in which a Kingfisher finding's offsets count decoded characters |
<!-- /generated:bounds -->

<!-- generated:collections -->
<details>
<summary>Every value of every named collection</summary>

| Constant | Values |
|---|---|
| `_PESEL_CENTURIES` in `detectors/_identifiers.py` | {0: 1900, 20: 2000, 40: 2100, 60: 2200, 80: 1800} |
| `_IBAN_LENGTHS` in `detectors/formats/_payments.py` | {'AD': 24, 'AE': 23, 'AL': 28, 'AT': 20, 'AZ': 28, 'BA': 20, 'BE': 16, 'BG': 22, 'BH': 22, 'BI': 27, 'BR': 29, 'BY': 28, 'CH': 21, 'CR': 22, 'CY': 28, 'CZ': 24, 'DE': 22, 'DJ': 27, 'DK': 18, 'DO': 28, 'EE': 20, 'EG': 29, 'ES': 24, 'FI': 18, 'FK': 18, 'FO': 18, 'FR': 27, 'GB': 22, 'GE': 22, 'GI': 23, 'GL': 18, 'GR': 27, 'GT': 28, 'HN': 28, 'HR': 21, 'HU': 28, 'IE': 22, 'IL': 23, 'IQ': 23, 'IS': 26, 'IT': 27, 'JO': 30, 'KW': 30, 'KZ': 20, 'LB': 28, 'LC': 32, 'LI': 21, 'LT': 20, 'LU': 20, 'LV': 21, 'LY': 25, 'MC': 27, 'MD': 24, 'ME': 22, 'MK': 19, 'MN': 20, 'MR': 27, 'MT': 31, 'MU': 30, 'NI': 28, 'NL': 18, 'NO': 15, 'OM': 23, 'PK': 24, 'PL': 28, 'PS': 29, 'PT': 25, 'QA': 29, 'RO': 24, 'RS': 22, 'RU': 33, 'SA': 24, 'SC': 31, 'SE': 24, 'SI': 19, 'SK': 24, 'SM': 27, 'ST': 25, 'SV': 28, 'TL': 23, 'TN': 24, 'TR': 26, 'UA': 29, 'VA': 22, 'VG': 24, 'XK': 20} |
| `_GEORGIAN` in `detectors/people/__init__.py` | 4304 to 4351 |
| `_UNIT` in `classify/weights.py` | {'name': 1, 'sibling': 1, 'words': 1, 'backs': 1, 'values': 1, 'lowers': -1} |
| `_ABSENT_ON_WINDOWS` in `cli/_paths.py` | {21, 123, 1921} |
| `_NIR_NO_MONTH` in `detectors/_identifiers.py` | {0, 13, 14, 15, 16, 17, 18, 19} |
| `_TFN_WEIGHTS` in `detectors/_identifiers.py` | {9: (1, 4, 3, 7, 5, 8, 6, 9, 10), 8: (10, 7, 8, 4, 6, 3, 5, 1)} |
| `_VERHOEFF_STEP` in `detectors/_identifiers.py` | (1, 5, 7, 6, 2, 8, 3, 0, 9, 4) |
| `_PGP_SECRET_KEY_TAGS` in `detectors/credentials.py` | {5, 7} |
| `_HETU_CENTURIES` in `detectors/_identifiers.py` | {'+': 1800, '-': 1900, 'Y': 1900, 'X': 1900, 'W': 1900, 'V': 1900, 'U': 1900, 'A': 2000, 'B': 2000, 'C': 2000, 'D': 2000, 'E': 2000, 'F': 2000} |
| `_CF_ODD` in `detectors/_identifiers.py` | {'0': 1, '1': 0, '2': 5, '3': 7, '4': 9, '5': 13, '6': 15, '7': 17, '8': 19, '9': 21, 'A': 1, 'B': 0, 'C': 5, 'D': 7, 'E': 9, 'F': 13, 'G': 15, 'H': 17, 'I': 19, 'J': 21, 'K': 2, 'L': 4, 'M': 18, 'N': 20, 'O': 11, 'P': 3, 'Q': 6, 'R': 8, 'S': 12, 'T': 14, 'U': 16, 'V': 10, 'W': 22, 'X': 25, 'Y': 24, 'Z': 23} |
| `_VERHOEFF_PRODUCT` in `detectors/_identifiers.py` | ((0, 1, 2, 3, 4, 5, 6, 7, 8, 9), (1, 2, 3, 4, 0, 6, 7, 8, 9, 5), (2, 3, 4, 0, 1, 7, 8, 9, 5, 6), (3, 4, 0, 1, 2, 8, 9, 5, 6, 7), (4, 0, 1, 2, 3, 9, 5, 6, 7, 8), (5, 9, 8, 7, 6, 0, 4, 3, 2, 1), (6, 5, 9, 8, 7, 1, 0, 4, 3, 2), (7, 6, 5, 9, 8, 2, 1, 0, 4, 3), (8, 7, 6, 5, 9, 3, 2, 1, 0, 4), (9, 8, 7, 6, 5, 4, 3, 2, 1, 0)) |
| `_CARD_NETWORKS` in `detectors/formats/_payments.py` | {'visa': (('4', '4', {13, 16, 19}),), 'mastercard': (('51', '55', {16}), ('2221', '2720', {16})), 'american_express': (('34', '34', {15}), ('37', '37', {15})), 'diners_club': (('300', '305', {14, 16, 17, 18, 19}), ('36', '36', {14, 16, 17, 18, 19}), ('38', '39', {16, 17, 18, 19})), 'jcb': (('3528', '3589', {16, 17, 18, 19}),), 'discover': (('6011', '6011', {16, 17, 18, 19}), ('644', '649', {16, 17, 18, 19}), ('65', '65', {16, 17, 18, 19})), 'unionpay': (('62', '62', {16, 17, 18, 19}),), 'mir': (('2200', '2204', {16, 17, 18, 19}),), 'maestro': (('50', '50', {16, 17, 18, 19}), ('56', '69', {16, 17, 18, 19}))} |
| `_CLASSES` in `detectors/formats/_text.py` | bytes translated: 49 -> 48, 50 -> 48, 51 -> 48, 52 -> 48, 53 -> 48, 54 -> 48, 55 -> 48, 56 -> 48, 57 -> 48, 66 -> 65, 67 -> 65, 68 -> 65, 69 -> 65, 70 -> 65, 71 -> 65, 72 -> 65, 73 -> 65, 74 -> 65, 75 -> 65, 76 -> 65, 77 -> 65, 78 -> 65, 79 -> 65, 80 -> 65, 81 -> 65, 82 -> 65, 83 -> 65, 84 -> 65, 85 -> 65, 86 -> 65, 87 -> 65, 88 -> 65, 89 -> 65, 90 -> 65 |
| `_WIDE_CLASSES` in `detectors/formats/_text.py` | bytes translated: 49 -> 48, 50 -> 48, 51 -> 48, 52 -> 48, 53 -> 48, 54 -> 48, 55 -> 48, 56 -> 48, 57 -> 48, 63 -> 48, 66 -> 65, 67 -> 65, 68 -> 65, 69 -> 65, 70 -> 65, 71 -> 65, 72 -> 65, 73 -> 65, 74 -> 65, 75 -> 65, 76 -> 65, 77 -> 65, 78 -> 65, 79 -> 65, 80 -> 65, 81 -> 65, 82 -> 65, 83 -> 65, 84 -> 65, 85 -> 65, 86 -> 65, 87 -> 65, 88 -> 65, 89 -> 65, 90 -> 65 |
| `_HEX_CLASSES` in `detectors/formats/_text.py` | bytes translated: 45 -> 58, 48 -> 104, 49 -> 104, 50 -> 104, 51 -> 104, 52 -> 104, 53 -> 104, 54 -> 104, 55 -> 104, 56 -> 104, 57 -> 104, 65 -> 104, 66 -> 104, 67 -> 104, 68 -> 104, 69 -> 104, 70 -> 104, 97 -> 104, 98 -> 104, 99 -> 104, 100 -> 104, 101 -> 104, 102 -> 104 |
| `_WIDE` in `extras/kingfisher.py` | (('utf-16-le', 2), ('utf-16-be', 2), ('utf-32-le', 4), ('utf-32-be', 4)) |

</details>
<!-- /generated:collections -->

### Numbers written inside functions

The numbers below are written inside functions, not as named constants, and none is a choice of shtum's: a position, a weight, a modulus or a date offset that a format or an issuer's check defines, a bit mask of a binary format, a position or a width in a record the code reads, or a number a definition fixes. Each row lists the numbers each of its functions writes, as often as it writes them.

<!-- generated:inline -->
<details>
<summary>Every number written inside a function</summary>

| Where, with its numbers | How it was set | What they are |
|---|---|---|
| `_aadhaar` in `detectors/_identifiers.py`: `8` | as the format, standard or issuer defines it | The eight rows the Verhoeff permutation table cycles through, for an Indian Aadhaar number |
| `_birth_number` in `detectors/_identifiers.py`: `2 x2, 4 x2, 6, 9 x2, 10, 11 x2, 20 x2, 50 x2, 54, 1900, 2000` | as the format, standard or issuer defines it | The numbers of a Czech or Slovak birth number and its check, as its issuer defines them |
| `_bsn` in `detectors/_identifiers.py`: `8 x2, 9, 11` | as the format, standard or issuer defines it | The numbers of a Dutch citizen service number and its check, as its issuer defines them |
| `_cartao_cidadao` in `detectors/_identifiers.py`: `2 x3, 4, 9, 10, 36` | as the format, standard or issuer defines it | The numbers of a Portuguese citizen card number and its check, as its issuer defines them |
| `_codice_fiscale` in `detectors/_identifiers.py`: `2 x2, 9, 11, 15 x3, 26, 31, 41, 71` | as the format, standard or issuer defines it | The numbers of an Italian codice fiscale and its check, as its issuer defines them |
| `_cpf` in `detectors/_identifiers.py`: `9 x2, 10 x7, 11 x3` | as the format, standard or issuer defines it | The numbers of a Brazilian CPF and its check, as its issuer defines them |
| `_cpr` in `detectors/_identifiers.py`: `2 x2, 4 x2, 6, 1900, 2000` | as the format, standard or issuer defines it | The positions of the day, month and year of a Danish CPR number, and the two centuries its year is read in, as its issuer defines them |
| `_dihedral` in `detectors/_identifiers.py`: `5 x9` | as the format, standard or issuer defines it | The order of the rotations in the dihedral group the Verhoeff check digit algorithm computes in |
| `_dni` in `detectors/_identifiers.py`: `23` | as the format, standard or issuer defines it | The modulus of a Spanish DNI's check letter, as its issuer defines it |
| `_fodselsnummer` in `detectors/_identifiers.py`: `2 x4, 3 x4, 4 x4, 5 x3, 6 x3, 7 x2, 8, 9 x4, 10 x3, 40 x4, 1900, 2000` | as the format, standard or issuer defines it | The numbers of a Norwegian national identity number and its check, as its issuer defines them |
| `_hetu` in `detectors/_identifiers.py`: `2 x2, 4 x2, 6 x3, 7, 10 x2, 31` | as the format, standard or issuer defines it | The numbers of a Finnish personal identity code and its check, as its issuer defines them |
| `_icao` in `detectors/_identifiers.py`: `3 x2, 7, 9 x2, 10, 36` | as the format, standard or issuer defines it | The numbers of an ICAO 9303 document number and its check, as its issuer defines them |
| `_mod11_check` in `detectors/_identifiers.py`: `11 x3` | as the format, standard or issuer defines it | The modulus of a mod 11 check digit |
| `_nif` in `detectors/_identifiers.py`: `2, 8 x2, 9, 11 x2` | as the format, standard or issuer defines it | The numbers of a Portuguese tax number and its check, as its issuer defines them |
| `_nino` in `detectors/_identifiers.py`: `2` | as the format, standard or issuer defines it | The length of the two-letter prefix of a UK National Insurance number |
| `_nir` in `detectors/_identifiers.py`: `3, 5 x3, 7 x2, 13 x2, 97 x2` | as the format, standard or issuer defines it | The numbers of a French NIR and its check, as its issuer defines them |
| `_pan` in `detectors/_identifiers.py`: `3` | as the format, standard or issuer defines it | The position of the letter that tells a taxpayer type in an Indian PAN |
| `_permutations` in `detectors/_identifiers.py`: `7, 10 x2` | as the format, standard or issuer defines it | The eight rows of the Verhoeff permutation table, the identity row and seven more, and its ten digits |
| `_personnummer` in `detectors/_identifiers.py`: `-10, 2 x2, 4 x2, 6, 60 x2, 1900, 2000` | as the format, standard or issuer defines it | The numbers of a Swedish personal identity number and its check, as its issuer defines them |
| `_pesel` in `detectors/_identifiers.py`: `2 x2, 3 x3, 4 x2, 6, 7 x2, 9 x2, 10 x4, 20 x2` | as the format, standard or issuer defines it | The positions, weights, moduli and date offsets of a Polish PESEL and its check, as its issuer defines them |
| `_ppsn` in `detectors/_identifiers.py`: `7 x2, 8 x3, 9 x2, 23` | as the format, standard or issuer defines it | The numbers of an Irish PPSN and its check, as its issuer defines them |
| `_steuer_id` in `detectors/_identifiers.py`: `2, 3 x2, 10 x8, 11 x2` | as the format, standard or issuer defines it | The numbers of a German tax identification number and its check, as its issuer defines them |
| `_tfn` in `detectors/_identifiers.py`: `11` | as the format, standard or issuer defines it | The modulus of an Australian tax file number's check |
| `luhn` in `detectors/_identifiers.py`: `2 x2, 9 x2, 10` | as the format, standard or issuer defines it | The positions, doubling and modulus of the Luhn check |
| `_macaroon` in `detectors/_checks.py`: `4`; `_base64` in `detectors/_decoding.py`: `4`; `_user_and_password` in `detectors/credentials.py`: `4`; `_decoded` in `detectors/randomness.py`: `4` | as the format, standard or issuer defines it | The four characters of a base64 group, to which padding rounds a run up |
| `_macaroon_v2` in `detectors/_checks.py`: `2` | as the format, standard or issuer defines it | The end-of-section byte and the signature's tag that come before the signature's length in a version 2 macaroon |
| `_varint` in `detectors/_checks.py`: `7, 127, 128` | as the format, standard or issuer defines it | The bits a byte of a variable-length integer carries, their mask and the continuation bit |
| `_table` in `detectors/_runs.py`: `256` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The number of byte values a run's lookup table covers |
| `_item` in `detectors/_syntax.py`: `2, 3 x2`; `_line_local` in `detectors/_syntax.py`: `2 x2, 3` | follows from the layout of what the code reads: a position, a slice bound or a width | The positions of the arguments in the tuples Python's regular-expression parser returns, and of the pairs in this module's own summary of a pattern |
| `_State.evaluate` in `detectors/rules/_filters.py`: `2 x8, 3 x3`; `_callee` in `detectors/rules/_filters.py`: `2`; `_check` in `detectors/rules/_filters.py`: `2 x4` | follows from the layout of what the code reads: a position, a slice bound or a width | The positions of a filter program's node's children in the tuple the parser builds, and the number of arguments a filter's regular-expression function takes |
| `merge` in `scanner/_overlaps.py`: `2 x2, 3 x2` | follows from the layout of what the code reads: a position, a slice bound or a width | The positions of the end and the winning finding in the record of a merged span |
| `_children` in `detectors/credentials.py`: `32` | as the format, standard or issuer defines it | The bit of a DER tag that marks an element as constructed |
| `_declares` in `detectors/credentials.py`: `4, 128` | as the format, standard or issuer defines it | The four characters of a base64 group, and the bit every OpenPGP packet's first byte sets |
| `_der_key` in `detectors/credentials.py`: `2, 4, 48 x2` | as the format, standard or issuer defines it | The DER tags of an INTEGER, an OCTET STRING and a SEQUENCE |
| `_is_jose` in `detectors/credentials.py`: `5` | as the format, standard or issuer defines it | The segments of a JWE, the compact serialisation whose header names an `enc` |
| `_jwts` in `detectors/credentials.py`: `3, 5` | as the format, standard or issuer defines it | The segments of a JWS and of a JWE |
| `_pgp_tag` in `detectors/credentials.py`: `2, 15, 63, 64` | as the format, standard or issuer defines it | The bit that marks an OpenPGP packet header as new-format, and the masks and shift that read its tag in either format |
| `_tlv` in `detectors/credentials.py`: `2 x6, 127, 128` | as the format, standard or issuer defines it | The tag and length bytes that open a DER element, the bit that marks a length as long-form and the mask that reads how many bytes it takes |
| `_ends` in `detectors/credentials.py`: `2` | follows from the layout of what the code reads: a position, a slice bound or a width | The slice that reads the character after a full stop |
| `_ssns` in `detectors/formats/_national_ids.py`: `3 x3, 5 x2, 6` | as the format, standard or issuer defines it | The ends of the area and the group of a US social security number, and the positions of its two separators |
| `_national_ids` in `detectors/formats/_national_ids.py`: `2`; `_starts_cleanly` in `detectors/formats/_text.py`: `2` | follows from the layout of what the code reads: a position, a slice bound or a width | The position of the character before the separator just before a match |
| `_ipv6s` in `detectors/formats/_networks.py`: `2 x2` | as the format, standard or issuer defines it | The fewest colons an IPv6 address holds |
| `_macs` in `detectors/formats/_networks.py`: `12 x2` | as the format, standard or issuer defines it | The hex digits of a MAC address, all zeros or all F of which is refused |
| `_ibans` in `detectors/formats/_payments.py`: `2` | as the format, standard or issuer defines it | The length of the country code an IBAN opens with |
| `_mod97` in `detectors/formats/_payments.py`: `4 x2, 36, 97` | as the format, standard or issuer defines it | The characters moved to the end, the base of letters and the modulus of the IBAN check |
| `_coordinates` in `detectors/formats/_places.py`: `2, 90, 180` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The degrees a latitude and a longitude may reach, and the number of the longitude's group in the pattern |
| `_merged` in `detectors/_tokenizer/__init__.py`: `2` | as the format, standard or issuer defines it | The two adjacent parts a byte-pair merge joins |
| `_glued` in `detectors/names/__init__.py`: `2` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The fewest pieces a glued word splits into |
| `_name_and_table` in `detectors/names/__init__.py`: `-2`; `_trimmed` in `detectors/names/__init__.py`: `-2` | follows from the layout of what the code reads: a position, a slice bound or a width | The element before the last: a field path's table segment, the word before a name's last |
| `_table_words` in `detectors/names/__init__.py`: `2` | follows from the layout of what the code reads: a position, a slice bound or a width | The part after the last dot of a dotted table name |
| `_letters` in `detectors/packs/_addresses.py`: `1114112` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The number of Unicode code points, 0x110000 |
| `parse` in `detectors/packs/_parse.py`: `2` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The fewest tokens a part of a rule's name holds; a single token is a word |
| `_full_name` in `detectors/people/__init__.py`: `2 x2` | follows from the layout of what the code reads: a position, a slice bound or a width | The position of a word's text in its (start, end, text) record |
| `_whole_value` in `detectors/people/__init__.py`: `2 x5` | follows from the layout of what the code reads: a position, a slice bound or a width | The position of a word's text in its (start, end, text) record, and the two words of `Family, Given` that come before any further words |
| `_declared` in `detectors/randomness.py`: `4 x4` | as the format, standard or issuer defines it | The bytes of the length that prefixes an SSH key's algorithm name |
| `_identified` in `detectors/randomness.py`: `1000` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The milliseconds in a second |
| `_identities` in `detectors/randomness.py`: `8, 10, 12, 16 x2, 24, 32, 128, 160` | as the format, standard or issuer defines it | The characters and bits of a UUID, an ObjectId, a KSUID and a ULID, and the base of a hex time |
| `_class_end` in `detectors/rules/_dialects.py`: `2 x2`; `_engine_class` in `detectors/rules/_dialects.py`: `2 x2`; `_escape` in `detectors/rules/_dialects.py`: `2 x2`; `python_pattern` in `detectors/rules/_dialects.py`: `2 x4` | follows from the layout of what the code reads: a position, a slice bound or a width | The width of a two-character escape, of the `\b` before a `{`, and of a character class's `[:`, `:]` and `[^` |
| `_Budget.read` in `readers/__init__.py`: `20 x2` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The bits that turn bytes into MiB in a refusal's message |
| `_field_items` in `cli/_scanning.py`: `2` | follows from the layout of what the code reads: a position, a slice bound or a width | Where the first slice of a field's path checked as a name ends: it takes the segment after the document's, and later slices take each segment after it up to the whole path |
| `Metrics.f1` in `eval/scoring.py`: `2` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The 2 of the F1 formula, twice precision times recall over their sum |
| `NER.detect` in `extras/ner/__init__.py`: `2` | follows from the layout of what the code reads: a position, a slice bound or a width | The position of a window's text in its record |
| `Scanner.classify` in `scanner/__init__.py`: `2` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The stack level a warning is attributed to: the caller of `classify` |
| `_lines` in `scanner/_pairs.py`: `-2` | follows from the layout of what the code reads: a position, a slice bound or a width | A line number two before the first, so the first line never continues a block |
| `_quoted_value` in `scanner/_pairs.py`: `2` | follows from a definition: a formula, a unit, the size of a character set or an integer type | The two quotes around a quoted value |

</details>
<!-- /generated:inline -->

### What the check reads

`just lint` runs `scripts/pages.py check`, which rebuilds this page from the code and the shipped files and fails when the rebuilt page differs from the committed one; `just pages` rewrites it. A number the page has no row for also stops the rebuild, naming the number, until a row is written.

The check reads these forms of number. A number of one of them whose value is changed, or that is added or removed, fails it:

- A module constant named in upper case whose value is written with a number, also inside a module-level `if`, `try`, `with`, `match` or loop. The page shows the value the constant holds after import, every element of a collection and the step of a range included, so a rewrite that leaves the value as it is, such as `3 * 4` for `12`, passes.
- Any other number but 0, 1 and -1 written in a module of the package: in a function's or a class's body; in what a function or a class writes outside its body, such as an annotation, a default argument, a decorator, a base class or a class keyword; in a constant's annotation; and in any module-level statement other than an assignment to upper-case names. A function's numbers are compared as a sorted list with repeats, so a number moved to another function fails.
- A number in a shipped TOML file other than the two fitted ones, by its key path, as each value with the number of entries carrying it.
- The weight of each kind of evidence in every fit, every knot of every curve, and the `version` of the two fitted files.
- A module constant of `scripts/fit_weights.py` and `scripts/calibrate.py` written with a number.
- A shipped file that is neither Python nor TOML: its presence, and the count and the range of the numbers it holds. A text file's numbers, read after unzipping where its name ends in `.gz`, are its runs of the digits 0 to 9, where a run, a point and a second run read as one number; the numbers of `detectors/_tokenizer/cl100k_base.bin.gz` are the bytes that give each sequence's length.

The check does not read these. A change that leaves a number in one of these forms passes it:

- A number written as text: a digit string such as the card prefix `"51"`, the US social security number area `"000"` or the French NIR's Corsica code `"19"`, the text of a regular expression such as the `{2,12}` of a pattern, a format specification such as the `.3f` of `{:.3f}`, a message, a docstring or a comment.
- 0, 1 and -1 written anywhere but in the value of an upper-case module constant, and a constant whose value holds no number but a 0 or 1 used as an index, as in `parents[1]`.
- `True`, `False` and a complex number such as `2j`.
- The order of a function's numbers, and which expression holds each: two numbers swapped inside one function pass.
- A constant assigned more than once in a module: only the value it holds after import shows.
- A number in the two fit scripts other than in their upper-case module constants.
- Any other key of the two fitted files.
- In another shipped file: a sign before a number, the bytes of each sequence in `cl100k_base.bin.gz`, and a number changed inside the file's range, so a change that keeps the count, the smallest and the largest number passes.
- A table the code computes from numbers it lists, such as the Verhoeff permutation table.
- A Python file outside the package other than the two fit scripts, and every other file outside the package.


## A worked example

### Name, sibling and values

<!-- generated:sums -->
![first_name: contributions add up to a fused score, read off the person_name curve](numbers-sums-first-name.svg)

<details>
<summary>The figures the chart draws for `first_name`</summary>

| Evidence | What was read | Amount | Kind | Weight | Weight times amount |
|---|---|---|---|---|---|
| `names:en` | `first_name token` | 0.9 | `name` | 0.699 | 0.6291 |
| `names:en` | `sibling: email_address` | 0.2 | `sibling` | 0.6213 | 0.1243 |
| Fused score |  |  |  |  | 0.7534 |

</details>

`first_name` holds `Ana`, `Li`, beside `email`, `plan`. The `person_name` curve has the knots (0.6291, 0.9375) and (0.7768, 0.9375) around 0.7534, so the verdict scores 0.9375.

![email: contributions add up to a fused score, read off the email_address curve](numbers-sums-email.svg)

<details>
<summary>The figures the chart draws for `email`</summary>

| Evidence | What was read | Amount | Kind | Weight | Weight times amount |
|---|---|---|---|---|---|
| `formats` | 2 of 2 distinct values hold it, best score 0.8 | 0.8 | `values` | 1.2316 | 0.9853 |
| `names:en` | `email token` | 0.9 | `name` | 0.7003 | 0.6303 |
| Fused score |  |  |  |  | 1.6156 |

</details>

`email` holds `ana.ruiz@example.com`, `li.wei@example.org`, beside `first_name`, `plan`. The `email_address` curve has the knots (0.9853, 0.9745) and (1.6156, 1) around 1.6156, so the verdict scores 1.
<!-- /generated:sums -->

The column `first_name` has no values worth a finding: its evidence is its name and a sibling. The column `email` has both a name and values. Each chart stacks the contributions into the fused score and reads that score off the entity's curve; the folded table beside it shows each piece of evidence, the weight of its kind for the verdict's entity, and the contribution.

### Siblings and the threshold

<!-- generated:siblings -->
![A column called name reads a higher score as each sibling is added](numbers-siblings.svg)

<details>
<summary>The figures the chart draws</summary>

| Siblings beside `name` | Fused score | Calibrated score | Verdict |
|---|---|---|---|
| none | 0.2796 | 0.1053 | none |
| `email` | 0.4039 | 0.1667 | none |
| `email`, `phone` | 0.5282 | 0.5556 | `person_name` |

</details>
<!-- /generated:siblings -->

A bare column called `name` is weak evidence on its own, and each kind of sibling adds a little. The calibrated score crosses the verdict threshold only when enough has added up: a column named `name` in a table with no personal siblings gets no entity.

### Reading between two knots

<!-- generated:interpolation -->
The `person_name` curve has the knots (0.4039, 0.1667) and (0.5282, 0.5556), one on each side of the threshold. A fused score of 0.466 lies halfway between them, so it reads the precision halfway between theirs: `0.1667 + (0.5556 - 0.1667) * (0.466 - 0.4039) / (0.5282 - 0.4039)`, which is 0.361.
<!-- /generated:interpolation -->

### An adjudicator's pick

When a field's name and values disagree, an adjudicator's pick adds the pick weight to that candidate's fused score. When the pick is a group, each entity and each group under it takes the covered signal, which multiplies its fused score by one plus the covered value and so halves it. The field is fused again and read off the adjudicated curve of its entity, group or all fields, which the tables above list as `adjudicated`. When that leaves the field without an entity the deterministic verdict stands; it stands too when a group pick covered other candidates and fusing again ends on an entity neither offered nor the deterministic verdict.
