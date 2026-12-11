# Entities

Every finding and verdict names an entity from one taxonomy of nested groups. A group is an entity id too, and an entity may belong to several groups: `email_address` sits under `contact`, which sits under `personal`. A caller can act on `contact` or `credential` without listing what lies beneath, and `Taxonomy().ancestors("email_address")` walks the groups above an entity, nearest first.

A group with no parent is a top-level group. Weights and calibration curves are fitted per entity and per top-level group, so a top-level group is also the level an entity falls back to when it has none of its own: [the numbers behind a verdict](../how-it-works/numbers.md) lists them.

## Built-in entities

<!-- generated:entities -->
| Entity | Groups | Description |
|---|---|---|
| `personal` | none, a top-level group | Information about an identifiable natural person. |
| `person_name` | `personal` | A natural person's name, in whole or in part. |
| `given_name` | `person_name` | A person's given name, also called a first name or forename. |
| `family_name` | `person_name` | A person's family name, also called a surname or last name. |
| `full_name` | `person_name` | A person's given and family names together. |
| `nickname` | `person_name` | A name a person goes by instead of their legal one: a nickname, alias, stage name or chosen name. |
| `date_of_birth` | `personal` | A person's date of birth. |
| `birthplace` | `personal`, `location` | The city, region, country or hospital of a person's birth. |
| `age` | `personal` | A person's age. |
| `gender` | `personal` | A person's gender or sex. |
| `marital_status` | `personal` | A person's marital or partnership status: single, married, divorced, widowed or in a civil partnership. |
| `nationality` | `personal` | A person's nationality or citizenship. |
| `immigration_status` | `personal` | A person's legal status in a country: citizen by birth or naturalisation, permanent resident, visa holder or refugee. |
| `residence_country` | `personal`, `location` | The country a person lives in. |
| `education_level` | `personal` | A person's level of education or qualification. |
| `vehicle_identifier` | `personal` | A vehicle's registration plate or identification number, which leads to its keeper. |
| `access_badge_number` | `personal` | The number of a badge or card that opens a building, a car park or another physical space. |
| `customer_number` | `personal` | The number or reference by which a business knows a person as its customer. |
| `pep_status` | `personal` | Whether a person is a politically exposed person: one who holds or has held a prominent public office, or a relative or close associate of one. |
| `contact` | `personal` | A means of reaching a person. |
| `email_address` | `contact` | An email address. |
| `work_email_address` | `email_address` | An email address a person uses for work, on an employer's or organisation's domain. |
| `private_email_address` | `email_address` | An email address a person uses for themselves, on a mail provider's domain or one of their own. |
| `phone_number` | `contact` | A telephone or fax number. |
| `work_phone_number` | `phone_number` | A telephone or fax number of a person's workplace. |
| `private_phone_number` | `phone_number` | A person's own mobile or home telephone number. |
| `postal_address` | `contact`, `location` | A street address, or a line of one. |
| `work_address` | `postal_address` | The address of a person's workplace. |
| `home_address` | `postal_address` | The address a person lives at. |
| `emergency_contact` | `contact` | The details of the person to contact for someone in an emergency: their name, number or relationship. |
| `government_id` | `personal` | A number a state issues to identify a person. |
| `national_id_number` | `government_id` | A national identity, personal or social security number, in any country's format. |
| `us_ssn` | `national_id_number` | A United States Social Security number. |
| `tax_id` | `government_id` | A person's taxpayer identification number. |
| `passport_number` | `government_id` | A passport number. |
| `driver_license_number` | `government_id` | A driving licence number. |
| `professional_license_number` | `government_id` | A number licensing a person to practise a profession, such as medicine or law. |
| `employment` | `personal` | A person's work and pay. |
| `compensation` | `employment`, `financial` | A person's pay: a salary, wage, bonus or commission. |
| `occupation` | `employment` | A person's job or profession. |
| `employment_status` | `employment` | Whether, and how, a person is employed. |
| `career_history` | `employment` | A person's work history, education, skills or certifications, as on a CV. |
| `employee_number` | `employment` | The identifier an employer assigns to a member of staff. |
| `disciplinary_record` | `employment` | A warning, suspension, dismissal or other corrective action taken against an employee. |
| `performance_review` | `employment` | An employer's rating, review or feedback on an employee's performance. |
| `sick_leave` | `employment`, `health` | A record of a person's days off sick, medical leave or disability leave. |
| `online_identifier` | `personal` | An identifier tying online activity to a person: a network address, a device, a session or an account. |
| `ip_address` | `online_identifier` | An IPv4 or IPv6 address. |
| `mac_address` | `online_identifier` | A network interface's hardware address. |
| `device_id` | `online_identifier` | An identifier of a device, such as an IMEI or a hardware serial number. |
| `advertising_id` | `online_identifier` | A mobile advertising identifier. |
| `session_id` | `online_identifier` | An identifier of a web or application session, or the cookie carrying one. |
| `username` | `online_identifier` | An account name or handle. |
| `special_category` | `personal` | An attribute privacy law singles out for extra protection. |
| `health` | `special_category` | Health information: a condition, diagnosis, medication, allergy, disability or blood type, or a patient's identifier. |
| `allergy` | `health` | An allergy or intolerance to a food, a drug, an insect or something in the environment. |
| `clinical_information` | `health` | A clinical detail about a person: a diagnosis, treatment, medication, procedure, test result or vital sign. |
| `medical_record_number` | `health` | A number a health provider assigns to a patient's record. |
| `health_insurance_number` | `health` | A health insurance member, policy or beneficiary number. |
| `ethnicity` | `special_category` | A person's racial or ethnic origin. |
| `religion` | `special_category` | A person's religious or philosophical belief. |
| `political_opinion` | `special_category` | A person's political opinion or party affiliation. |
| `union_membership` | `special_category` | A person's trade union membership. |
| `sexual_orientation` | `special_category` | A person's sexual orientation or sex life. |
| `gender_identity` | `special_category` | A person's gender identity. |
| `genetic_data` | `special_category` | A person's genetic information. |
| `biometric_data` | `special_category` | A biometric identifier: a fingerprint, a face or voice template, an iris scan. |
| `criminal_record` | `special_category` | A person's criminal convictions or offences. |
| `financial` | none, a top-level group | An account, a payment instrument, or a person's pay. |
| `account_activity` | `financial` | The transactions, balances or other activity of a person's account, as a statement lists them. |
| `payment_card_number` | `financial` | A credit, debit or prepaid card number. |
| `card_security_code` | `financial` | A card verification code: a CVV, CVC or CID. |
| `crypto_wallet_address` | `financial` | A cryptocurrency wallet address. |
| `bank_account_number` | `financial` | A bank account number, in any country's format. |
| `iban` | `bank_account_number` | An International Bank Account Number. |
| `credential` | none, a top-level group | A secret that grants access. |
| `password` | `credential` | A password or passphrase. |
| `password_hash` | `credential` | A hashed password, in a modular-crypt or PHC format. |
| `pin` | `credential` | A personal identification number. |
| `private_key` | `credential` | A private cryptographic key. |
| `api_key` | `credential` | A key that authenticates a client to an API. |
| `secret` | `credential` | A random-looking secret that no more specific entity explains. |
| `access_token` | `credential` | A bearer token granting access. |
| `jwt` | `access_token` | A JSON Web Token. |
| `location` | none, a top-level group | A place or a position. |
| `geo_coordinates` | `location` | A latitude and longitude, a coordinate pair, or a geohash. |
| `postal_code` | `location` | A postal or ZIP code. |
<!-- /generated:entities -->

## Provider keys

<!-- generated:provider-keys -->
The vendored rule corpus reports 403 provider entities, one for each kind of key or token a rule recognises: 204 under `api_key`, 195 under `access_token`, 2 under `password`, 1 under `credential`, 1 under `private_key`. Each is named after its provider, and [`entities.toml` in the corpus folder](../../src/shtum/detectors/rules/corpus/entities.toml) lists every one with its description.
<!-- /generated:provider-keys -->

A provider's entity sits under the group that names the kind of secret it is, so a finding for one is also a finding for that group and for `credential`.

## Adding an entity

`Taxonomy().extend("loyalty_number", ["personal"])` returns a taxonomy that also knows a caller-defined entity under the groups named. A detector that reports it, and a `Scanner` built with that taxonomy, make it part of every result; [adding a detector](../guide/detectors.md) shows the whole path. A built-in entity cannot be extended again, and a parent chain that loops is refused. For `shtum scan`, the `[entities]` table of a [config file](../CONFIG.md#entities) declares entities the same way.
