# The numbers behind a verdict

A field's verdict rests on two kinds of number. Fitted numbers, which two files shipped with the package hold, are the weight of each kind of evidence and the curves that turn a sum of evidence into a score; a third shipped file, kept by hand, says what a field of each type may hold. Fixed numbers sit in the code: thresholds and tiers set by hand or chosen from a sweep. This page lists every fitted number, what the hand-kept file says each kind of field may hold, and every module constant of the package whose value the code writes as a number, a range or a collection of numbers. It says how each fitted number was fitted and on which data and how each deciding fixed number was set, and follows three columns through them. Every table below is read from the shipped files and the code, and the worked examples are run live, so they follow a refit.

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
| Weights | rounds | 200 | The most rounds of coordinate descent a fit runs; it stops earlier once no weight moves |
| Calibration | pairs for a curve of its own | 50 | An entity or group gets a curve of its own only from this many pairs; with fewer it reads the wider curve |
| Calibration | seeds of the generated tables | 20 | The generated tables of the synthetic training set come from this many seeds |
<!-- /generated:fit-settings -->

### Fitted weights

<!-- generated:weights -->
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

`src/shtum/classify/calibration.toml` holds, for each entity, each top-level group and every field pooled, a curve of knots, each a fused score and the precision measured there. `scripts/calibrate.py` fits them: weighted isotonic regression on each training field's top candidate, its fused score paired with whether the candidate, counted as its nearest built-in entity, is the field's label. The regression makes precision never fall as the score rises. An entity or group with too few pairs gets no curve and reads the wider one.

Fitting uses the shipped weights, so the curves belong to the weights present when the script ran: weights fitted again mean calibration fitted again. Real columns drive the fit, each weighing one. A field of the synthetic sets counts where its candidate is an entity no real column is labelled with, and elsewhere only above the highest score the real columns reach on a curve they give enough pairs. Verdicts fused again with an adjudicator's recorded answers, the ones where the answer changed the verdict, are fitted apart with each field weighing one, and give the adjudicated curves.

A score is read off the line joining the two knots around it. Above the last knot it reads the last knot's precision. Below the first knot it reads the line from zero to that knot, or the next wider curve's reading where that is lower. A score below zero reads 0. `scripts/calibrate.py` is run with `just calibrate`.

<!-- generated:curves -->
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

The remaining numbers are set in code. The first table holds the named numbers that set a score, a threshold, a share, a length or a reach that the scanner, a detector, the adjudicator, the file reader or the command applies; the second holds the rest. Those marked as chosen from a sweep come from the sweep `scripts/adjudicate.py` prints for the dispute rule and the weight of an adjudicator's pick, and were typed in. Every module constant whose value the code writes as a number, a range or a collection of numbers is on one of the two, and the pages check fails when one is on neither; a table the code computes, such as the Verhoeff product table, is not.

<!-- generated:fixed -->
| Number | Value | How it was set | Where | What it does |
|---|---|---|---|---|
| Verdict threshold | `0.5` | set by hand | `_THRESHOLD` in `classify/__init__.py` | A candidate is a verdict only when its calibrated score reaches this. |
| Command threshold | `0.5` | set by hand | `_THRESHOLD` in `cli/__init__.py` | `shtum scan` counts an item at or above this when `--threshold` is not given. |
| Binary probe | `8192` | set by hand | `_BINARY_PROBE` in `readers/__init__.py` | A file is skipped as binary when a NUL character appears among its first this many characters. |
| Group majority | `0.5` | set by hand | `_MAJORITY` in `classify/__init__.py` | A group is a candidate when the entities under it hold more than this share of the field's distinct values. |
| Group dominance | `0.8` | set by hand | `_DOMINANT` in `classify/__init__.py` | A group is a candidate only when no entity or group directly under it holds this share or more of the values the group holds. |
| Backing | `0.5` | set by hand | `_BACKING` in `classify/__init__.py` | A value-word signal scoring this or less counts as backing a name; a higher one counts as words that name the entity themselves. |
| Decimal places | `4` | set by hand | `_PLACES` in `classify/__init__.py` | Contributions and fused scores are rounded to this many places, the places calibration knots are fitted at. |
| Dispute: name | `0.4` | chosen from the adjudication sweep and typed in | `_NAMED` in `classify/__init__.py` | A field is disputed when its strongest name signal scores at least this and its values name an unrelated entity. |
| Dispute: values | `0.3` | chosen from the adjudication sweep and typed in | `_VALUED` in `classify/__init__.py` | ...and the values' strongest evidence is at least this. |
| Dispute: rival | `0.3` | chosen from the adjudication sweep and typed in | `_RIVAL` in `classify/__init__.py` | A field is also disputed when the top candidate and the next unrelated one are close and the lower scores at least this. |
| Dispute: margin | `0.1` | chosen from the adjudication sweep and typed in | `_MARGIN` in `classify/__init__.py` | ...and the two are within this of each other. |
| Adjudicator's pick | `0.7` | chosen from the adjudication sweep and typed in | `_CHOSEN` in `classify/__init__.py` | An adjudicator's pick adds this to the picked candidate's fused score. |
| Covered by a pick | `-0.5` | set by hand | `_COVERED` in `scanner/_adjudication.py` | An entity under a picked group has its fused score multiplied by one plus this, so the pick halves it. |
| Validated | `0.95` | set by hand | `VALIDATED` in `detectors/_tiers.py` | The score of a finding a checksum, a numbering plan or a decoded structure proves. |
| Structural | `0.8` | set by hand | `STRUCTURAL` in `detectors/_tiers.py` | The score of a finding only its grammar or structure supports. |
| Pattern | `0.5` | set by hand | `PATTERN` in `detectors/_tiers.py` | The score of a finding a pattern alone supports. |
| Pack rule: strong | `0.9` | set by hand | `SCORES` in `detectors/packs/_pack.py` | The signal a pack rule of tier `strong` gives its entity, and the signal of values drawn mostly from a word list that names its entity on its own. |
| Pack rule: weak | `0.4` | set by hand | `SCORES` in `detectors/packs/_pack.py` | The signal a rule of tier `weak` gives. |
| Pack rule: lowers | `-0.9` | set by hand | `SCORES` in `detectors/packs/_pack.py` | The signal a rule of tier `lowers` gives against its entity. |
| Sibling | `0.2` | set by hand | `_SIBLING_SCORE` in `detectors/names/__init__.py` | The signal a sibling's name, a value list that only backs a name, or a numeric range gives an entity the field's own name already signals. |
| Value words | `0.5` | set by hand | `MOSTLY` in `detectors/packs/_pack.py` | A word list names its entity when more than this share of a field's values lie within it, and a numeric range backs a name when more than this share of its numbers carry the range's decimals. |
| Shortest token text | `20` | set by hand | `_SHORT` in `detectors/_tokenizer/__init__.py` | A text under this many bytes has its line breaks removed before its bytes per token are measured. |
| Glued word piece | `2` | set by hand | `_MIN_PIECE` in `detectors/names/__init__.py` | Each part a glued or compound name word splits into has at least this many characters. |
| Compound word tail | `3` | set by hand | `_MIN_TAIL` in `detectors/names/__init__.py` | A word split off the end of a compound name word has at least this many characters. |
| Rule confidence: high | `0.9` | set by hand | `CONFIDENCE` in `detectors/rules/__init__.py` | The score of a rule match whose filter program sets its confidence to `high`; a match whose program sets none scores the rule's own score from the corpus. |
| Rule confidence: medium | `0.7` | set by hand | `CONFIDENCE` in `detectors/rules/__init__.py` | The score a filter program's `medium` confidence gives. |
| Rule confidence: low | `0.5` | set by hand | `CONFIDENCE` in `detectors/rules/__init__.py` | The score a filter program's `low` confidence gives. |
| Rule specificity | `100` | set by hand | `SPECIFICITY` in `detectors/rules/__init__.py` | The specificity of a rule the corpus gives none; a match inside a match of a rule more specific than its own is dropped. |
| Random-looking run | `0.4` | set by hand | `_RANDOM` in `detectors/randomness.py` | The score of a random-looking run that is not hex. |
| Hex run | `0.2` | set by hand | `_HEX` in `detectors/randomness.py` | The score of a run of hex digits, which a digest and a secret share. |
| Bytes per token | `2.1` | set by hand | `_MAX_RATIO` in `detectors/randomness.py` | A run is random-looking only when `cl100k_base` needs a token for fewer than this many of its bytes. |
| Digits | `0.5` | set by hand | `_MAX_DIGITS` in `detectors/randomness.py` | ...and under this share of it is digits. |
| Entropy margin | `0.8` | set by hand | `_ENTROPY_MARGIN` in `detectors/randomness.py` | ...and its entropy is within this many bits of a random string of its length over the alphabet below. |
| Random alphabet | `62` | set by hand | `_ALPHABET` in `detectors/randomness.py` | The number of symbols the entropy of a random string of a candidate's length is measured over. |
| Base64 block | `4` | set by hand | `_BASE64_BLOCK` in `detectors/randomness.py` | A stretch of a path-like run is judged whole as one base64 value only when its length is a multiple of this. |
| Declaring context | `64` | set by hand | `_DECLARING` in `detectors/randomness.py` | A candidate is never flagged when the text at most this many characters before it declares it a digest or an SSH key. |
| Identifier time ahead | `31536000` | set by hand | `_YEAR` in `detectors/randomness.py` | An identifier's embedded time is plausible up to this many seconds after now. |
| Earliest KSUID | `1483228800` | set by hand | `_KSUID_EARLIEST` in `detectors/randomness.py` | ...and a KSUID's from this time on, in seconds since 1970. |
| Earliest ULID | `1262304000000` | set by hand | `_ULID_EARLIEST` in `detectors/randomness.py` | ...a ULID's from this time on, in milliseconds since 1970. |
| Earliest ObjectId | `1230768000` | set by hand | `_OBJECTID_EARLIEST` in `detectors/randomness.py` | ...and an ObjectId's from this time on, in seconds since 1970; a plausible time makes the candidate an identifier, never flagged. |
| Readable word head | `3` | set by hand | `_WORD_HEAD` in `detectors/randomness.py` | A word inside a candidate reads as a word only when its first part has at least this many characters. |
| Readable word ratio | `3` | set by hand | `_WORD_RATIO` in `detectors/randomness.py` | ...and `cl100k_base` reads that part as one token, or needs a token for more than this many of its bytes. |
| Dashed groups | `3` | set by hand | `_DASHED_PARTS` in `detectors/randomness.py` | A run split at `-`, `_` and `.` into at least this many groups of one length, at least half of them unreadable, is a token rather than words. |
| Letters of decoded text | `0.6` | set by hand | `_TEXT_LETTERS` in `detectors/randomness.py` | Base64 decoding to at least this share of letters, outside spaces, in two words or more, is plain text and never flagged. |
| Shortest run | `16` | set by hand | `_MIN_LENGTH` in `detectors/randomness.py` | The fewest characters a random-looking candidate has. |
| Longest run | `512` | set by hand | `_MAX_LENGTH` in `detectors/randomness.py` | The most characters a random-looking candidate has. |
| Open key block | `40` | set by hand | `_PEM_MIN_BASE64` in `detectors/credentials.py` | A private key block with no closing line is reported only when its body holds at least this many base64 characters. |
| URI user part reach | `256` | set by hand | `_USERINFO_WIDTH` in `detectors/formats/_emails.py` | An at sign is a URI's user part, not an email address, when a `://` with no break before the local part lies within this many characters of it. |
| Decoding depth | `5` | set by hand | `DEPTH` in `detectors/_decoding.py` | Encoded text is decoded and scanned again at most this many encodings deep. |
| Shortest base64 run | `12` | set by hand | `_BASE64_RUN` in `detectors/_decoding.py` | A run of base64 characters is decoded only when it has at least this many. |
| Shortest hex run | `16` | set by hand | `_HEX_RUN` in `detectors/_decoding.py` | A run of hex digits is decoded only when it has at least this many. |
| Shortest decoded text | `6` | set by hand | `_MIN_DECODED` in `detectors/_decoding.py` | Base64 or hex decoded text is scanned again only when it has at least this many characters... |
| Printable decoded text | `0.95` | set by hand | `_PRINTABLE` in `detectors/_decoding.py` | ...and at least this share of them print or are line breaks and tabs. |
| Sibling reach in text | `32` | set by hand | `_BLOCK_REACH` in `scanner/_keyed.py` | A name attached to a value in text takes as siblings at most this many names of its block on each side. |
| Inline pair value | `60` | set by hand | `_MID_LINE` in `scanner/_pairs.py` | A `key: value` pair inside a line is read only when its value has at most this many characters. |
| Object key reach | `256` | set by hand | `_KEY_WINDOW` in `scanner/_pairs.py` | The key naming a JSON object, which gives the pairs inside it their parent path, is looked for at most this many characters before its opening brace. |
| Private key length | `40` | set by hand | `_KEY_MATERIAL` in `scanner/_plausible.py` | A value named as a private key is plausible when it holds a key block's header, or has at least this many characters, no space and no more characters than the plausibility check allows a secret. |
| Context before a national id | `32` | set by hand | `_CONTEXT_REACH` in `detectors/formats/_national_ids.py` | A national id whose written form is common is found only when a word naming it appears within this many characters before it. |
| Lone given name | `0.3` | set by hand | `_LONE` in `detectors/people/__init__.py` | The score of a given name that is the whole value; a name of two words up to the longest name below scores as a pattern does. |
| Carriers of a lone name | `100` | set by hand | `_LONE_MIN_CARRIERS` in `detectors/people/__init__.py` | A lone given name is a finding only when at least this many people carry it. |
| Longest name | `4` | set by hand | `_MAX_WORDS` in `detectors/people/__init__.py` | A name holds at most this many words. |
| Kingfisher confidence: high | `0.9` | set by hand | `_SCORES` in `extras/kingfisher.py` | The score of a Kingfisher finding of `high` confidence. |
| Kingfisher confidence: medium | `0.7` | set by hand | `_SCORES` in `extras/kingfisher.py` | The score of a Kingfisher finding of `medium` confidence. |
| Kingfisher confidence: low | `0.5` | set by hand | `_SCORES` in `extras/kingfisher.py` | The score of a Kingfisher finding of `low` confidence. |
| Local model value length | `80` | set by hand | `_VALUE_CHARACTERS` in `extras/llm.py` | Each value sent to the local model is cut to this many characters. |
| Local model siblings | `40` | set by hand | `_SIBLINGS` in `extras/llm.py` | At most this many siblings' names are sent to the local model with a field. |
| NER window | `300` | set by hand | `_WINDOW` in `extras/ner/__init__.py` | The model reads a value in windows of this many words and punctuation marks. |
| NER stride | `250` | set by hand | `_STRIDE` in `extras/ner/__init__.py` | Each window starts this many words after the one before, so neighbouring windows overlap. |
| NER confidence floor | `0.5` | set by hand | `[model] threshold` in `extras/ner.toml` | A model finding scores the model's confidence and is reported only at or above this. |
| Coded categories | `20` | hand-kept file | `[categories] codes` in `classify/kinds.toml` | A boolean field, or an integer field of at most this many distinct values, may hold a category its name names. |
<!-- /generated:fixed -->

### Other named numbers

These restate what a format or a standard defines, limit the input a scan accepts or the work a precheck or a download does, size a cache, mark bytes inside the scanner, shape the output, name an operating system's error codes, or weigh a `Weights()` built with no weights.

<!-- generated:bounds -->
| Constant | Value | What it is |
|---|---|---|
| `_CLEAN` in `cli/__init__.py` | `0` | The exit code of a run where nothing counts |
| `_FOUND` in `cli/__init__.py` | `1` | The exit code of a run where an item counts |
| `_FAILED` in `cli/__init__.py` | `2` | The exit code of a run that failed |
| `_EXCERPT` in `cli/_masking.py` | `4` | The most characters an excerpt shows before its length |
| `_REDRAW_SECONDS` in `cli/_progress.py` | `0.1` | How often the progress bar redraws |
| `MAX_MEMBER` in `readers/__init__.py` | `268435456` | The largest archive member read, in bytes; a larger one is refused |
| `MAX_ARCHIVE` in `readers/__init__.py` | `1073741824` | The most bytes an archive's members decompress to; a larger archive is refused |
| `MAX_DEPTH` in `readers/__init__.py` | `3` | The deepest archives nest; a deeper one is refused |
| `MAX_MEMBERS` in `readers/__init__.py` | `100000` | The most members an archive holds; one with more is refused |
| `_FIELD_LIMIT` in `readers/_formats.py` | `2147483647` | The largest CSV field the reader accepts |
| `_DER_DEPTH` in `detectors/credentials.py` | `16` | The deepest a key's DER structure is parsed |
| `_BODY` in `detectors/_checks.py` | `30` | The length of a checksummed token's body, as its format defines it |
| `_CHECKSUM` in `detectors/_checks.py` | `6` | The length of the checksum such a token ends in |
| `_MACAROON_VERSION` in `detectors/_checks.py` | `2` | The macaroon version a PyPI token encodes |
| `_LOCATION` in `detectors/_checks.py` | `1` | A macaroon field's tag, as the format defines it |
| `_IDENTIFIER` in `detectors/_checks.py` | `2` | A macaroon field's tag, as the format defines it |
| `_VERIFICATION` in `detectors/_checks.py` | `4` | A macaroon field's tag, as the format defines it |
| `_SIGNATURE` in `detectors/_checks.py` | `6` | A macaroon field's tag, as the format defines it |
| `_SIGNATURE_SIZE` in `detectors/_checks.py` | `32` | The length of a macaroon's signature, as the format defines it |
| `_PESEL_CENTURIES` in `detectors/_identifiers.py` | `5 entries` | The century a Polish PESEL's month offset encodes, as the format defines it |
| `_IBAN_LENGTHS` in `detectors/formats/_payments.py` | `86 entries` | Each country's IBAN length, as the standard defines it |
| `_LOCAL_PART_WIDTH` in `detectors/formats/_emails.py` | `64` | The longest local part an email address has, as the standard defines it |
| `_BMP` in `detectors/formats/_emails.py` | `65536` | The first code point outside Unicode's basic plane |
| `_BMP` in `detectors/people/__init__.py` | `65536` | The first code point outside Unicode's basic plane |
| `_GEORGIAN` in `detectors/people/__init__.py` | `4304 to 4351` | The code points of the Georgian script, written without capitals |
| `_KSUID_EPOCH` in `detectors/randomness.py` | `1400000000` | The epoch a KSUID counts from, as the format defines it |
| `_MEMBER` in `detectors/_runs.py` | `1` | The byte that marks a character of a run in the copy a scan skips through |
| `_OPENINGS` in `detectors/_syntax.py` | `64` | The most openings a pattern's precheck lists |
| `_OPENING_WIDTH` in `detectors/_syntax.py` | `8` | The longest opening a pattern's precheck lists |
| `_LINES_APART` in `detectors/formats/_text.py` | `256` | How close two lines a precheck keeps are merged into one span to scan |
| `_CHUNK` in `extras/ner/__main__.py` | `1048576` | The bytes the model download reads at a time |
| `_UNIT` in `classify/weights.py` | `6 entries` | The weights of a `Weights()` built with none, not the shipped ones |
| `_REMEMBERED` in `detectors/_decoding.py` | `16384` | A cache size |
| `_REMEMBERED` in `detectors/randomness.py` | `16384` | A cache size |
| `_REMEMBERED` in `scanner/_pairs.py` | `16384` | A cache size |
| `_REMEMBERED_NAMES` in `detectors/names/__init__.py` | `65536` | A cache size |
| `_MEMOIZED_VALUES` in `detectors/names/__init__.py` | `4` | A cache size |
| `_ABSENT_ON_WINDOWS` in `cli/_paths.py` | `3 entries` | The Windows error codes that mean a path is absent |
| `_NIR_NO_MONTH` in `detectors/_identifiers.py` | `8 entries` | The month digits a French NIR may not hold, as the format defines it |
| `_TFN_WEIGHTS` in `detectors/_identifiers.py` | `2 entries` | The check weights of an Australian tax file number, by its length, as the format defines them |
| `_VERHOEFF_STEP` in `detectors/_identifiers.py` | `10 entries` | The permutation of the Verhoeff check digit algorithm |
| `_PGP_SECRET_KEY_TAGS` in `detectors/credentials.py` | `2 entries` | The OpenPGP packet tags of a secret key, as the format defines them |
<!-- /generated:bounds -->

Two further kinds of number belong to the data a detector reads. The rule corpus gives each provider rule its own keywords, entropy floor, token-ratio ceiling and score, and a language pack gives each rule its tier; neither is a number shtum fits.

Numbers written inline in the code, rather than named as a module constant, are not on this page. Among them are the bounds of what a value named in text may look like for each entity, in `src/shtum/scanner/_plausible.py`; the longest value read whole as one name, in `src/shtum/detectors/people/__init__.py`; the repetition counts inside regular expressions throughout `src/shtum/detectors/` and `src/shtum/scanner/`; and the defaults of constructor arguments, which the [detectors reference](../reference/detectors.md) gives.

## A worked example

### Name, sibling and values

The column `first_name` has no values worth a finding: its evidence is its name and a sibling. The column `email` has both a name and values. Each row shows the evidence, the weight of its kind for the verdict's entity, and the contribution; the sum is read off the entity's curve.

<!-- generated:sums -->
`first_name` holds `Ana`, `Li`, beside `email`, `plan`.

| Evidence | What was read | Amount | Kind | Weight | Weight times amount |
|---|---|---|---|---|---|
| `names:en` | `first_name token` | 0.9 | `name` | 0.699 | 0.6291 |
| `names:en` | `sibling: email_address` | 0.2 | `sibling` | 0.6213 | 0.1243 |
| Fused score |  |  |  |  | 0.7534 |

The `person_name` curve has the knots (0.6291, 0.9375) and (0.7768, 0.9375) around 0.7534, so the verdict scores 0.9375.

`email` holds `ana.ruiz@example.com`, `li.wei@example.org`, beside `first_name`, `plan`.

| Evidence | What was read | Amount | Kind | Weight | Weight times amount |
|---|---|---|---|---|---|
| `formats` | 2 of 2 distinct values hold it, best score 0.8 | 0.8 | `values` | 1.2316 | 0.9853 |
| `names:en` | `email token` | 0.9 | `name` | 0.7003 | 0.6303 |
| Fused score |  |  |  |  | 1.6156 |

The `email_address` curve has the knots (0.9853, 0.9745) and (1.6156, 1) around 1.6156, so the verdict scores 1.
<!-- /generated:sums -->

### Siblings and the threshold

A bare column called `name` is weak evidence on its own, and each kind of sibling adds a little. The calibrated score crosses the verdict threshold only when enough has added up: a column named `name` in a table with no personal siblings gets no entity.

<!-- generated:siblings -->
| Siblings beside `name` | Fused score | Calibrated score | Verdict |
|---|---|---|---|
| none | 0.2796 | 0.1053 | none |
| `email` | 0.4039 | 0.1667 | none |
| `email`, `phone` | 0.5282 | 0.5556 | `person_name` |
<!-- /generated:siblings -->

### Reading between two knots

<!-- generated:interpolation -->
The `person_name` curve has the knots (0.4039, 0.1667) and (0.5282, 0.5556), one on each side of the threshold. A fused score of 0.466 lies halfway between them, so it reads the precision halfway between theirs: `0.1667 + (0.5556 - 0.1667) * (0.466 - 0.4039) / (0.5282 - 0.4039)`, which is 0.361.
<!-- /generated:interpolation -->

### An adjudicator's pick

When a field's name and values disagree, an adjudicator's pick adds the pick weight to that candidate's fused score. When the pick is a group, each entity under it takes the covered signal, which multiplies that entity's fused score by one plus the covered value and so halves it. The field is fused again and read off the adjudicated curve of its entity, group or all fields, which the tables above list as `adjudicated`. When that leaves the field without an entity the deterministic verdict stands; it stands too when a group pick covered other candidates and fusing again ends on an entity neither offered nor the deterministic verdict.
