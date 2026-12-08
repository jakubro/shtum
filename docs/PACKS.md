# Language packs

A language pack is one TOML file holding everything shtum reads in one language: what a field's name says it holds and what it rules out, the words a field's values may hold, and the street addresses and postcodes of the countries that write in it. shtum ships `en` and the packs [reading other languages](guide/languages.md#choosing-packs) lists, each read only when a scanner names it; any other pack is a file you write to this format.

```python
from pathlib import Path

from shtum import Scanner

Scanner()  # en alone
Scanner(language=("en", "de"))  # two shipped packs
Scanner(language=("en", Path("packs/eo.toml")))  # en and a pack of your own
```

Each pack a scanner reads becomes a field-name detector of its own, `names:<language>`, and its address formats join the `formats` detector's. A pack is read as UTF-8. A pack holding an unknown key, a value of the wrong type or a regular expression outside the syntax below is refused with a `ValueError` naming the file and the key.

## Reading names

A field's name, and its table's name, are split into words before they are compared: `firstName`, `first_name` and `FIRST-NAME` all read `first name`. Every word, in names and in the pack alike, is lower-cased and then folded as the pack says (`strip_accents`, `folds`). The rules then look for runs of words at the end of the name, or at its start in a pack reading `head_first`.

| Key | Holds | Meaning |
|---|---|---|
| `language` | string, required | The pack's code; the detector is named `names:<language>`. |
| `rules` | list of tables, required | Runs of words that signal an entity; see [Rules](#rules). |
| `heads` | table of word lists | Named lists of single words a rule's veto reads, such as `things = ["company", "file"]`. |
| `siblings` | table of entity lists | Per entity, the entities whose names beside a field strengthen it: `person_name = ["email_address"]` gives a field named like a person beside one named like an email a sibling signal of 0.2. |
| `abbreviations` | table of strings | A word and what it spells out: `nm = "name"`. |
| `holders` | list of words | Words naming who holds a value (`customer`, `patient`): a glued word splits before them, and a qualifier after them stays. |
| `qualifiers` | list of words | Trailing words set aside, one at a time, after a word that is not a holder: `street_no` reads `street`. |
| `fillers` | list of strings | Values that mean nothing, left out before a field's values are read: `unknown`, `n/a`. |
| `values` | list of tables | Words a field's values may hold; see [Value words](#value-words). |
| `ranges` | list of tables | Numbers a field's values may hold; see [Value words](#value-words). |
| `strip_accents` | boolean | `true` reads `é` as `e`, `ñ` as `n`: every accent of the Latin script is dropped before comparing. |
| `folds` | list of `[spelling, reading]` pairs | Spellings read alike, rewritten in order after accents are stripped: `[["ae", "a"], ["oe", "o"]]` reads `Staatsangehoerigkeit` as `Staatsangehörigkeit` does. |
| `compounds` | boolean | `true` splits a word no rule reads whole before the longest pack word it ends in, again and again, so `Rechnungsadresse` reads `rechnungs adresse` and a veto sees `rechnungs`. Each part holds two characters or more, a split-off word three or more. |
| `head_first` | boolean | `true` reads a name from its last word to its first, for a language naming what a field holds before whose it is: `telephone_client` reads as `client telephone` would. A run then counts at the start of the name, a veto reads the word after the run (`nom_entreprise` is no person), and a table is named by the first word of its own name, a schema before a dot left out. A first word that is a holder, or one the pack knows nowhere such as a table's prefix, may be set aside: `client_telephone` and `cli_telephone` read `telephone`. Runs are still written in the name's own order: `"date_de_naissance"`. |
| `addresses` | table | The street addresses and postcodes the pack finds in values; see [Addresses](#addresses). |

### Rules

| Key | Holds | Meaning |
|---|---|---|
| `entity` | string, required | The entity the rule signals, from the scanner's taxonomy. |
| `tier` | `strong`, `weak` or `lowers`, required | `strong` signals 0.9, `weak` 0.4, `lowers` -0.9, evidence against the entity. |
| `tokens` | list of strings, required | The runs, each written as an identifier is: `"first_name"`, `"date_of_birth"`. |
| `position` | `end`, `whole`, `end-of-longer` or `anywhere` | Where a run counts: at the end of a name (the default), only as the whole name, only at the end of a longer name, or anywhere in it. |
| `not_after` | name of a `heads` list | A word of that list just before the run turns the signal into a `lowers` one: `company_name` is not a person. |
| `not_in_table` | name of a `heads` list | A bare name whose table is named by a word of that list, or its plural, lowers the signal: `name` in a table `products`. |

Where runs for several entities match the same name, only the longest counts. A scanner weighs each signal by the weight fitted for its kind — a name, a sibling, value words, a backing, a lowering — and its entity, as [`src/shtum/classify/weights.toml`](../src/shtum/classify/weights.toml) holds them; a lowering keeps its starting weight of -1, which no training column moves.

### Value words

A `values` table lists words a field's values may hold. Its values, `fillers` left out, give its entity at 0.9 when one of its `words` appears among them and more than half lie within its `words` and `also`; a value written whole in one of its `patterns` counts as one of its `words`. A list that `backs` a name gives its entity a signal of 0.2 only when the field's own name signals it; `m` and `f` mean a gender only in a field named for one.

| Key | Holds | Meaning |
|---|---|---|
| `entity` | string, required | The entity the words hold. |
| `source` | string, required | Where the words come from. |
| `words` | list of strings, required unless `patterns` is given | Words that hold the entity. |
| `patterns` | list of patterns | Shapes of values that hold the entity, each matched against a whole value as the field holds it, inside RE2 syntax: `'(?:A|B|AB|O)[+-]'`. |
| `also` | list of strings | Words that count only beside `words`. |
| `backs` | boolean | `true` for a list that only backs a name; its entity must be signalled by a rule. |

A `ranges` table backs a name with numbers: values that are all numbers between `low` and `high`, most of them written with at least `decimals` decimals, add 0.2 to its entity in a field whose own name signals it.

| Key | Holds | Meaning |
|---|---|---|
| `entity` | string, required | The entity the numbers back; a rule must signal it. |
| `low` | number, required | The lowest value. |
| `high` | number, required | The highest value, above `low`. |
| `decimals` | whole number, required | How many decimals most values are written with, at least: a latitude's 4, an age's 0. |

## Addresses

The `addresses` table describes, as regular expressions, the streets a pack's countries write and what may follow them.

| Key | Holds | Meaning |
|---|---|---|
| `streets` | list of patterns, required | Each a street: its name, its type and its house number in the order the country writes them. |
| `locality` | pattern | What may follow a street: a town, a postcode, a region, a country. It extends the address when it ends clear of letters and digits. |
| `postcodes` | list of pattern names | Patterns under `patterns` that are a postcode standing alone, found as `postal_code`. |
| `lists` | table of word lists | Named lists a pattern reads. |
| `patterns` | table of patterns | Named patterns other patterns read. |
| `precheck` | RE2 pattern | A pattern every text holding an address matches; the dataframe engines skip the texts it misses. Every text when left out. |
| `postcode_precheck` | RE2 pattern | The same, for postcodes standing alone. |

An address scores 0.8, as does a postcode standing alone. Neither is found touching a letter or digit on either side.

A pattern is a Python regular expression kept inside RE2 syntax: no lookaround, backreference or conditional. Within it, `{name}` stands for:

- a list: any one of its words, longest first, as written; `{name:upper}` adds each word's upper-case spelling;
- a pattern: that pattern, in a group of its own; a pattern may not refer to itself;
- `{upper}` or `{lower}`: one upper-case or lower-case letter of any script.

A street pattern may hold one named group, `(?P<type>...)`, the street's type: a match whose type runs on into a letter or digit, as `Streetcar` does, is not a street. A precheck may name lists only; it is read by the dataframe engines, so `\p{Nd}` there matches any decimal digit.

## An example

An invented pack, for a language written as Esperanto is:

```toml
language = "eo"
strip_accents = true
compounds = true
holders = ["kliento"]
fillers = ["nekonata"]

[heads]
things = ["firmao", "dosiero", "produkto"]

[abbreviations]
nom = "nomo"

[[rules]]
entity = "person_name"
tier = "strong"
tokens = ["persona_nomo", "familia_nomo"]

[[rules]]
entity = "person_name"
tier = "weak"
tokens = ["nomo"]
not_after = "things"

[[rules]]
entity = "postal_address"
tier = "strong"
tokens = ["adreso"]

[[values]]
entity = "gender"
source = "written by hand"
words = ["vira", "virina"]

[addresses]
streets = ['(?P<type>{types}) {proper}(?: {proper}){0,2} \d{1,4}']
locality = ',? \d{5} {proper}'
precheck = '(?i){types}'

[addresses.lists]
types = ["Strato", "Avenuo"]

[addresses.patterns]
proper = '{upper}{lower}+'
```

With it, `familia_nomo` and `kliento_familia_nomo` read as a person's name, `firmao_nomo` and `dosieronomo` do not, `fakturadreso` reads `faktur adreso` and so a postal address, a field of `vira` and `virina` holds a gender, and `Strato Rozoj 14, 10115 Verdurbo` is a postal address.
