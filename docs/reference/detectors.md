# Detectors

A detector is anything with a `name`, the `entities` it may report, and either `detect(texts)` returning findings (a value detector) or `assess(field, siblings)` returning signals about a field (a field detector). The built-in set is a field-name detector per language pack, then `Formats`, `Credentials`, `Rules` and `Randomness`; the others are opt-in. `Scanner([*Scanner().detectors, mine])` adds a detector to the built-in set, [adding a detector](../guide/detectors.md) writes one, and a [config file](../CONFIG.md) adds the opt-in detectors and detectors of your own to `shtum scan`.

| Detector | Kind | Name in a result | Finds | Comes with |
|---|---|---|---|---|
| `FieldNames` | field | `names:<language>` | What a field's name says it holds, per language | The base install, in the built-in set |
| `Formats` | value | `formats` | Email addresses, phone numbers, payment cards, IBANs, IP and MAC addresses, national identity and tax numbers, coordinates, street addresses and postcodes | The base install, in the built-in set |
| `Credentials` | value | `credentials` | Private key blocks, JWTs, password hashes, passwords in URIs, `Bearer` tokens and `Basic` credentials | The base install, in the built-in set |
| `Rules` | value | `betterleaks:<rule id>` | Provider keys and tokens, and passwords and keys no provider prefix gives away | The base install, in the built-in set |
| `Randomness` | value | `randomness` | Random-looking secrets no rule explains | The base install, in the built-in set |
| `PersonNames` | value | `people` | Person names in lone values | The base install, opt-in |
| `NER` | value | `ner` | Person names, street addresses and special categories in free text | The `ner` extra, opt-in |
| `Presidio` | value | `presidio:<TYPE>` | Whatever a Presidio analyzer finds, mapped onto the taxonomy | The `presidio` extra, opt-in |
| `Kingfisher` | value | `kingfisher:<rule id>` | Whatever Kingfisher's rules find | The `kingfisher` extra, opt-in |
| `LocalModel` | adjudicator | `llm` | Settles fields whose evidence points two ways | The base install, opt-in |

`FieldNames`, `Formats`, `Credentials`, `Rules`, `Randomness` and `PersonNames` import from `shtum.detectors`; `NER`, `Presidio`, `Kingfisher` and `LocalModel` from `shtum.extras.ner`, `shtum.extras.presidio`, `shtum.extras.kingfisher` and `shtum.extras.llm`.

## FieldNames

```python
FieldNames(pack="en")
```

Signals what a field holds from its name, its table's name and its siblings' names, read from a [language pack](../PACKS.md): a shipped code or the path of a pack file. `Scanner` builds one per pack its `language` names. Raises `ValueError` for an unknown language or a malformed pack, naming the file and the rule.

- A name is split into lowercase words, so `firstName`, `first_name` and `FIRST-NAME` all read `first name`, and each word is folded as the pack folds its own words.
- A run of words that a pack rule lists signals its entity: strong, weak or lowering, by the rule's tier. Where runs for several entities match, only the longest counts.
- Abbreviations, digits and glued words are read as their parts: `cust_nm`, `street1` and `lastname` read `customer name`, `street 1` and `last name`; trailing numbers and qualifier words are set aside, so `street_2` and `fax_no` read `street` and `fax`.
- A sibling adds a signal to an entity the field's own name already signals, once for each kind of sibling the pack lists for it.
- Values drawn mostly from one of the pack's word lists signal its entity as strongly as a name; a list that only backs a name, and a numeric range, add to an entity the name signals.
- In `en`, the word lists of gender, ethnicity, religion and sexual orientation signal their entity on their own. The lists of education levels, occupations, country names, blood groups, ICD-10 code shapes and the single letters `m`, `f` and `x`, and the numeric ranges of coordinates and ages, only back a field whose name already signals the entity.
- A signal below zero is evidence against its entity: `company_name` is not a person, and `mac_address` is not a postal address.

## Formats

```python
Formats(language="en")
```

Finds the formats a checksum, a grammar or a numbering plan can prove. A card, IBAN or SSN failing its check is not reported.

| Entity | Found by |
|---|---|
| `email_address` | A local part, an at sign and a domain |
| `phone_number` | International numbers a numbering plan reads, national numbers by shape |
| `payment_card_number` | Card patterns proven by the Luhn check and the issuer's lengths |
| `iban` | Country formats proven by the mod-97 check |
| `ip_address`, `mac_address` | The shapes the standard library and a separator rule accept |
| `us_ssn` | The US Social Security number's structure |
| `national_id_number`, `tax_id` | The national identity and tax numbers of Germany, France, Spain, Portugal, Italy, the Netherlands, Poland, Czechia, Slovakia, the UK, Ireland, Sweden, Finland, Norway, Denmark, Canada, Australia, Brazil and India, each by its issuer's check |
| `geo_coordinates` | Decimal coordinate pairs |
| `postal_address`, `postal_code` | The street addresses and postcodes of the language packs the scanner reads |

A national identity or tax number is reported alone where its written form makes a chance match rare, and otherwise only within a few characters after a word naming it, as in `BSN: 123456782`. A UK National Insurance number, which carries no check, is found by its issued prefix letters. An identity card number of Germany, Italy or Portugal is found only after a word naming the card.

Scores are 0.95 where a checksum or a numbering plan validates the match, 0.8 where only its structure does, and 0.5 for a pattern alone, such as a phone number written without its country code or a coordinate pair. A pattern-only match overlapping a stronger one is dropped. Street addresses and postcodes score 0.8; for `en` they cover the US, the UK, Canada, Australia and Ireland. A UK or Canadian postcode is also found on its own, as `postal_code`; a US ZIP code, an Australian postcode or an Eircode is part of an address only.

## Credentials

```python
Credentials()
```

Finds credentials whose own text says what they are, as `private_key`, `jwt`, `password_hash`, `password`, `access_token` and `credential`.

| Found | Score |
|---|---|
| A private key whose body decodes to its key structure; a JWT whose header decodes to JSON naming an algorithm | 0.95 |
| A password hash; a password in a URI; an encrypted key block with `Proc-Type` headers; a `Bearer` token of 16 characters or more mixing letter cases or holding a digit, reported as `access_token`; a `Basic` value decoding to `user:password`, reported as `credential` | 0.8 |
| A key block whose body does not parse as the key its label declares: redacted, truncated or a placeholder; marked `fails its structure` | 0.8 |

A key quoted line by line in source code is read through its quotes, `+` and continuation marks. Public keys, certificates and bare digests are not reported.

## Rules

```python
Rules(corpus=None, *, taxonomy=None)
```

Finds provider keys and tokens with the rules of a secret-rule corpus; `None` reads the vendored [Betterleaks](https://github.com/betterleaks/betterleaks) corpus. Its entities are one per provider rule, each under `api_key`, `access_token` or another group of `credential`; [Entities](entities.md) describes them as one family.

- A rule runs only on text holding one of its keywords, and its finding spans the secret part of the match.
- A match whose secret fails the rule's entropy floor, token-ratio ceiling, stop lists or required lists is dropped, as is one inside a match of a more specific rule. A rule carrying a filter program drops what it discards, and the confidence the program sets scores the match.
- A match of a generic rule is dropped wherever a match of a rule that is not generic overlaps it.
- Overlapping matches of several rules are one finding over their union, under the nearest group their entities share, naming every rule; rules whose entities share no group are reported apart.
- GitHub and npm tokens are checked against the CRC32 they end in and PyPI tokens against the macaroon they encode, offline. A token failing its check is marked in `special_use` and a passing one scores 0.95 or more.

## Randomness

```python
Randomness()
```

Flags random-looking strings of 16 to 512 characters that no other finding explains, as `secret`. A candidate is a run of letters, digits, `+`, `/`, `_` and `-`, with up to two `=` of padding, and a short readable prefix such as `sess_` is set aside before it is judged.

- A run of hex digits scores 0.2: a digest and a hex secret look alike.
- Any other run scores 0.4 when `cl100k_base` needs a token for fewer than 2.1 of its bytes, under half of it is digits, and its entropy is within 0.8 bits of a random string of its length over 62 symbols.
- Never flagged: UUIDs of every version, ULIDs, KSUIDs and ObjectIds whose embedded time is plausible; runs of digits; values that declare themselves a digest (a `sha512-` integrity string, a Go sum after `h1:`, an image digest after `sha256:`), an SSH public key or certificate, and base64 that decodes to plain text.
- `speed` extra: with `tiktoken` installed its encoder counts the tokens, and the counts are the same.

The scanner drops a `secret` finding wherever another finding overlaps it.

## PersonNames

```python
PersonNames()
```

Finds person names with lists of given and family names drawn from Wikidata (CC0); not part of the built-in set.

- Two to four words starting with a given name and ending with a family name score 0.5, as does `Family, Given` making up a whole value.
- A lone given name carried by at least 100 people scores 0.3 when it is the whole value, unless it is in lower case.
- A name holding or followed by an organisation or place word is not reported, nor is a given-first name starting with an article, a preposition or a colour, nor a lone month or weekday.
- The lists hold one-word names in their native script and in English, carried by at least ten people with a Wikidata entry. They favour names common among notable people, which leans European and historical, and miss names written without spaces between their parts, as Chinese and Japanese names often are.

## NER

```python
from shtum.extras.ner import NER

NER(model=None, *, batch_size=16)
```

Finds person names, street addresses and the special categories (health, religion, political opinion, sexual orientation, ethnicity and biometric data) in free text with a local model. `model=None` reads the default model, [nvidia/gliner-PII](https://huggingface.co/nvidia/gliner-PII) under the NVIDIA Open Model License, from `shtum/models/gliner-pii` under `$XDG_CACHE_HOME`, or `~/.cache` when it is unset; a path reads the model in that directory. Nothing is downloaded here: `python -m shtum.extras.ner` fetches the default model's pinned files.

The model is read at the first text that reaches it, not when the detector is built. Only a value holding two words of letters in a row reaches the model, in windows of 300 words and punctuation marks, `batch_size` windows at a time. A finding scores the model's confidence, at least 0.5; parts of a name separated only by spaces become one name. Raises `ImportError` naming the extra when it is not installed, `FileNotFoundError` naming the command that fetches the model when the directory lacks one, and `ValueError` for a batch size under 1.

## Presidio

```python
from shtum.extras.presidio import Presidio

Presidio(analyzer=None, *, language="en")
```

Reports what a Presidio analyzer finds, each Presidio type mapped onto shtum's taxonomy. `analyzer=None` runs Presidio's predefined recognizers for `language` with no NLP model and checks email domains against the public-suffix list `tldextract` ships, so nothing is downloaded or fetched. Dates, URLs, places and organisation identifiers are dropped; a type the mapping does not know is reported as `personal` and listed in `Presidio.unmapped`. Each finding names its type as `presidio:<TYPE>`.

## Kingfisher

```python
from shtum.extras.kingfisher import Kingfisher

Kingfisher(rules=None)
```

Reports what Kingfisher's rules find, never checking a secret with its provider. `rules=None` loads Kingfisher's built-in rules. A rule Kingfisher takes from Betterleaks reports the entity shtum's rule corpus gives it or its rule family; one the corpus leaves out as an identifier or a public value is not reported, and any other rule reports `credential`. Each finding spans the secret and names its rule as `kingfisher:<rule id>`.

## LocalModel

```python
from shtum.extras.llm import LocalModel

LocalModel(url="http://127.0.0.1:8080/v1", model="local", *, limit=50, values=10, timeout=60.0)
```

An `Adjudicator` that asks a model served on this machine, over the OpenAI-compatible chat completions API, which candidate a disputed field holds. `url` is the API's base, such as llama.cpp's `http://127.0.0.1:8080/v1` or Ollama's `http://localhost:11434/v1`, and `model` the name it serves the model under.

- A field is sent with its name, its parent path, its siblings' names (40 at most), its type hint, its description, and up to `values` of its distinct values, each cut to 80 characters. Candidates go with their descriptions, and the answer is constrained to one of them or `none`.
- No proxy is used, so nothing leaves the machine: the URL's host must be `localhost`, in 127.0.0.0/8 or `::1`, and its scheme http or https, else `ValueError`.
- At most `limit` fields are asked about per `classify` call; `None` asks about all.
- `asked` counts the fields it has been asked about and `unparseable` the answers that named no candidate and no `none`.
- Raises `OSError` when the model does not answer, answers with an HTTP error or sends a reply that is not well-formed HTTP; the scanner then leaves the remaining verdicts as they are.
