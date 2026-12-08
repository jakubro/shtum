"""A field's name, its table's name and its siblings' names say what it holds, from a data pack."""

from __future__ import annotations

import pickle
import tomllib
from importlib import resources
from pathlib import Path

import pytest

from shtum import Field, FieldDetector, Scanner, Signal
from shtum.detectors import FieldNames


PERSON_WORDS = (
    "first_name",
    "last_name",
    "middle_name",
    "given_name",
    "family_name",
    "sur_name",
    "surname",
    "forename",
    "maiden_name",
    "customer_name",
    "contact_name",
    "employee_name",
    "patient_name",
    "author_name",
    "recipient",
    "recipient_name",
    "owner",
    "author",
    "contact",
)

HAND_LABELLED = {
    "FirstName": "person_name",
    "firstName": "person_name",
    "first-name": "person_name",
    "first_name": "person_name",
    "__first_name__": "person_name",
    "billing_first_name": "person_name",
    "customer_first_name": "person_name",
    "billing_last_name": "person_name",
    "user_last_name": "person_name",
    "CUSTOMER_SURNAME": "person_name",
    "curator-full-name": "person_name",
    "full_name": "person_name",
    "legalGivenName": "person_name",
    "parcel_recipient": "person_name",
    "display_name": "person_name",
    "curator_display_name": "person_name",
    "curator_name": "person_name",
    "applicant_name": "person_name",
    "brand_x_name": "person_name",
    "name": "person_name",
    "name@curators": "person_name",
    "first_name@sites": "person_name",
    "project_owner": "person_name",
    "report_author": "person_name",
    "event_contact": "person_name",
    "campaign_recipient": "person_name",
    "account_contact_name": "person_name",
    "vendor_first_name": "person_name",
    "team_surname": "person_name",
    "street_address": "postal_address",
    "billing_address": "postal_address",
    "customer_address": "postal_address",
    "street": "postal_address",
    "address_line_1": "postal_address",
    "Latitude": "geo_coordinates",
    "pickup_lat": "geo_coordinates",
    "dropoffLng": "geo_coordinates",
    "store-longitude": "geo_coordinates",
    "GPS": "geo_coordinates",
    "venue_geohash": "geo_coordinates",
    "store_latitude": "geo_coordinates",
    "DateOfBirth": "date_of_birth",
    "dateOfBirth": "date_of_birth",
    "date-of-birth": "date_of_birth",
    "member_dob": "date_of_birth",
    "PATIENT_BIRTH_DATE": "date_of_birth",
    "applicant-birthday": "date_of_birth",
    "bornOn": "date_of_birth",
    "employee_date_of_birth": "date_of_birth",
    "SSN": "national_id_number",
    "customer_ssn": "national_id_number",
    "customer-nino": "national_id_number",
    "national_insurance_number": "national_id_number",
    "id_number": "national_id_number",
    "sin": "national_id_number",
    "employee_tax_id": "tax_id",
    "tax_id": "tax_id",
    "tin": "tax_id",
    "holderPassportNumber": "passport_number",
    "passport_number": "passport_number",
    "DriversLicense": "driver_license_number",
    "IBAN": "iban",
    "primary_iban": "iban",
    "payout_bank_account_number": "bank_account_number",
    "cardNumber": "payment_card_number",
    "billing-credit-card": "payment_card_number",
    "stored_cvv": "card_security_code",
    "Password": "password",
    "admin_password": "password",
    "passwd": "password",
    "pwd": "password",
    "user_password_hash": "password_hash",
    "password_digest": "password_hash",
    "password_salt": "credential",
    "key": "credential",
    "partnerApiKey": "api_key",
    "appClientSecret": "api_key",
    "aws_secret_access_key": "api_key",
    "signing-private-key": "private_key",
    "webhook_secret": "secret",
    "otp_secret": "secret",
    "oauth_token_secret": "secret",
    "OAUTH_REFRESH_TOKEN": "access_token",
    "session_token": "access_token",
    "reset_password_token": "access_token",
    "confirmation_token": "access_token",
    "unlock_token": "access_token",
    "remember_token": "access_token",
    "rememberToken": "access_token",
    "api_token": "access_token",
    "id_token": "access_token",
    "bearer_token": "access_token",
    "next_page_token": "access_token",
    "token": "access_token",
    "Diagnosis": "health",
    "primary_diagnosis_code": "health",
    "patientAllergies": "health",
    "BLOOD_TYPE": "health",
    "current-medication": "health",
    "icd10Code": "health",
    "diagnosis_notes": "health",
    "patient_diagnosis": "health",
    "Ethnicity": "ethnicity",
    "self_reported_race": "ethnicity",
    "employee_ethnicity": "ethnicity",
    "memberReligion": "religion",
    "SEXUAL_ORIENTATION": "sexual_orientation",
    "declared-gender-identity": "gender_identity",
    "Salary": "compensation",
    "employee_annual_salary": "compensation",
    "hourlyWage": "compensation",
    "GROSS_PAY": "compensation",
    "sales-commission": "compensation",
    "quarterly_bonus": "compensation",
    "sales_rep_commission": "compensation",
    "employee_bonus": "compensation",
    "net_pay": "compensation",
    "email": "email_address",
    "email_address": "email_address",
    "phone_number": "phone_number",
    "work_phone": "phone_number",
    "msisdn": "phone_number",
    "cell": "phone_number",
    "tel": "phone_number",
    "IpAddress": "ip_address",
    "last_login_ip": "ip_address",
    "user_ip": "ip_address",
    "deviceId": "device_id",
    "MAC_ADDRESS": "mac_address",
    "ga_cookie_id": "session_id",
    "web-visitor-id": "online_identifier",
    "gender": "gender",
    "sex": "gender",
    "age": "age",
    "nationality": "nationality",
    "job_title": "occupation",
    "username": "username",
    "postcode": "postal_code",
    "vendor_annual_salary": "compensation",
    "email_billing_address": "postal_address",
    "IPAddr": "ip_address",
    "GEOHash": "geo_coordinates",
    "EMailAddress": "email_address",
    "ipv4_address": "ip_address",
    "IPv6Address": "ip_address",
    "hashed_password": "password_hash",
    "encrypted_password": "password_hash",
    "national_id_number": "national_id_number",
    "year_of_birth": "date_of_birth",
    "firstname": "person_name",
    "zip4": "postal_code",
}

ORDINARY = (
    "total_amount",
    "created_at",
    "updated_at",
    "status",
    "row_count",
    "id",
    "user_id",
    "customer_id",
    "account_id",
    "order_id",
    "widget_count",
    "checksum",
    "content_hash",
    "cache_key",
    "token_type",
    "secret_question",
    "city",
    "country",
    "language",
    "condition",
    "treatment",
    "procedure",
    "account_number",
    "bic",
    "swift_code",
    "sort_code",
    "routing_number",
    "card_last4",
    "cell_count",
    "mobile_app_version",
    "number",
    "filename",
    "hostname",
    "performance_rating",
    "termination_reason",
    "manager_notes",
    "department",
    "amount",
    "price",
    "preferred_way_to_pay",
)


def names() -> FieldNames:
    """The shipped English detector, built per call so mutation testing maps each test to it."""

    return FieldNames()


def field(name: str) -> Field:
    """A field from `column` or `column@table`."""

    column, _, table = name.partition("@")

    return Field(path=(table, column) if table else (column,))


def positive(signals: list[Signal]) -> set[str]:
    """The entities the signals argue for."""

    return {signal.entity for signal in signals if signal.score > 0}


def total(signals: list[Signal], entity: str) -> float:
    """The summed score of every signal for `entity`."""

    return sum(signal.score for signal in signals if signal.entity == entity)


def shipped_heads(name: str) -> list[str]:
    """One head list of the shipped English pack."""

    text = resources.files("shtum.detectors.packs").joinpath("en.toml").read_text(encoding="utf-8")

    return tomllib.loads(text)["heads"][name]


class TestSpellings:
    @pytest.mark.parametrize("name", ["first_name", "firstName", "FIRST-NAME", "First Name"])
    def test_every_spelling_gives_the_same_signal(self, name: str) -> None:
        assert names().assess(field(name)) == [
            Signal("person_name", 0.9, "names:en", "first_name token"),
        ]

    @pytest.mark.parametrize(
        ("name", "entity"),
        [
            ("IPAddress", "ip_address"),
            ("customerSSN", "national_id_number"),
            ("addressLine1", "postal_address"),
            ("ICD10Code", "health"),
        ],
    )
    def test_acronyms_and_digits_split_where_a_reader_would(self, name: str, entity: str) -> None:
        assert positive(names().assess(field(name))) == {entity}


class TestNotAPerson:
    @pytest.mark.parametrize(
        "name",
        ["company_name", "product_name", "company_full_name", "site_display_name"],
    )
    def test_a_thing_named_before_name_lowers_it(self, name: str) -> None:
        signals = names().assess(field(name))

        assert positive(signals) == set()
        assert total(signals, "person_name") < 0

    @pytest.mark.parametrize(
        "table",
        ["sites", "stores", "accounts", "suppliers", "companies", "branches", "crm_suppliers"],
    )
    def test_a_bare_name_in_a_table_named_for_things_lowers_it(self, table: str) -> None:
        signals = names().assess(field(f"name@{table}"))

        assert positive(signals) == set()
        assert total(signals, "person_name") < 0

    def test_a_person_word_after_a_thing_word_is_still_a_person(self) -> None:
        missed = [
            f"{head}_{word}"
            for head in shipped_heads("things")
            for word in PERSON_WORDS
            if "person_name" not in positive(names().assess(field(f"{head}_{word}")))
        ]

        assert missed == []


class TestWeakNames:
    @pytest.mark.parametrize(
        ("name", "entity", "strong"),
        [
            ("name", "person_name", "first_name"),
            ("key", "credential", "password_salt"),
            ("token", "access_token", "refresh_token"),
            ("hash", "password_hash", "password_hash"),
        ],
    )
    def test_an_ambiguous_name_signals_below_an_unambiguous_one(
        self,
        name: str,
        entity: str,
        strong: str,
    ) -> None:
        weak = total(names().assess(field(name)), entity)

        assert 0 < weak < total(names().assess(field(strong)), entity)

    @pytest.mark.parametrize("name", ["cache_key", "content_hash"])
    def test_a_weak_word_ending_a_longer_name_signals_nothing(self, name: str) -> None:
        assert names().assess(field(name)) == []

    @pytest.mark.parametrize(
        ("name", "entity"),
        [("remember_token", "access_token"), ("webhook_secret", "secret")],
    )
    def test_token_or_secret_ending_a_longer_name_is_unambiguous(
        self,
        name: str,
        entity: str,
    ) -> None:
        run = name.rpartition("_")[2]

        assert names().assess(field(name)) == [Signal(entity, 0.9, "names:en", f"{run} token")]


class TestLowering:
    def test_a_vetoed_compound_falls_back_to_the_word_it_ends_in(self) -> None:
        assert positive(names().assess(field("vendor_annual_salary"))) == {"compensation"}
        assert positive(names().assess(field("vendor_salary"))) == set()


class TestSiblings:
    def test_first_and_last_name_each_strengthen_the_other(self) -> None:
        first, last = Field(path=("people", "first_name")), Field(path=("people", "last_name"))

        alone = total(names().assess(first), "person_name")

        assert total(names().assess(first, [last]), "person_name") > alone
        assert names().assess(last, [first])[-1] == Signal(
            "person_name",
            0.2,
            "names:en",
            "sibling: person_name",
        )

    def test_an_email_beside_a_bare_name_strengthens_it(self) -> None:
        name, email = Field(path=("people", "name")), Field(path=("people", "email"))

        assert names().assess(name, [email]) == [
            Signal("person_name", 0.4, "names:en", "name token"),
            Signal("person_name", 0.2, "names:en", "sibling: email_address"),
        ]

    def test_the_field_itself_among_its_siblings_adds_nothing(self) -> None:
        first = Field(path=("people", "first_name"))

        assert names().assess(first, [first]) == names().assess(first)

    def test_a_field_with_no_name_is_refused(self) -> None:
        with pytest.raises(ValueError, match="path"):
            names().assess(Field(path=()))

        with pytest.raises(ValueError, match="path"):
            names().assess(Field(path=("people", "name")), [Field(path=())])

        with pytest.raises(ValueError, match="path"):
            names().assess(Field(path=("colour",), values=("red",)), [Field(path=())])


LOWERED = [
    ("academic_year_code", "card_security_code"),
    ("academic_year_code", "pin"),
    ("email_street", "postal_address"),
    ("affiliate_commission", "compensation"),
    ("refund_compensation", "compensation"),
    ("supplier_vat_number", "tax_id"),
    ("merchant_tax_id", "tax_id"),
]
NOT_POSTAL = ["ip_address", "EMailAddress", "IPv4Address", "ipv6_address"]


@pytest.mark.parametrize(("name", "entity"), LOWERED)
def test_a_name_lowers_what_it_rules_out(name: str, entity: str) -> None:
    signals = names().assess(field(name))

    assert entity not in positive(signals)
    assert total(signals, entity) < 0


@pytest.mark.parametrize("name", NOT_POSTAL)
def test_an_address_that_names_its_own_kind_is_not_postal(name: str) -> None:
    assert total(names().assess(field(name)), "postal_address") == 0


@pytest.mark.parametrize(
    ("column", "sibling"),
    [("sku", "email"), ("company_name", "email")],
    ids=["a name that signals nothing", "a vetoed name"],
)
def test_a_sibling_rescues_neither_a_name_that_signals_nothing_nor_a_vetoed_one(
    column: str,
    sibling: str,
) -> None:
    assert (
        positive(names().assess(Field(path=("t", column)), [Field(path=("t", sibling))])) == set()
    )


class TestValues:
    @pytest.mark.parametrize(
        ("values", "entity"),
        [
            (("male", "female", "female"), "gender"),
            (("Male", "Female", "Unknown", "Other"), "gender"),
            (("White", "Black", "Asian", "Hispanic"), "ethnicity"),
        ],
    )
    def test_a_column_of_one_lists_words_gets_its_entity_from_its_values_alone(
        self,
        values: tuple[str, ...],
        entity: str,
    ) -> None:
        (verdict,) = Scanner().classify([Field(("export", "c3"), values)])

        assert verdict.entity == entity

    @pytest.mark.parametrize(
        "values",
        [
            ("White", "Black"),
            ("Primary",),
            ("M", "F", "F"),
            ("Master's degree", "Secondary school", "Doctorate"),
            ("nurse", "electrician", "accountant"),
            ("France", "Brazil", "Japan"),
            (51.507351, -33.86882, 40.712776),
            (1, 2, 2),
        ],
        ids=[
            "colours",
            "ambiguous",
            "letters",
            "education",
            "occupation",
            "countries",
            "range",
            "codes",
        ],
    )
    def test_values_that_only_back_a_name_give_no_verdict_alone(
        self,
        values: tuple[object, ...],
    ) -> None:
        field = Field(("export", "c3"), values)

        assert names().assess(field) == []
        assert Scanner().classify([field])[0].entity is None

    @pytest.mark.parametrize(
        ("name", "values", "entity", "detail"),
        [
            ("sex", ("M", "F"), "gender", "values: gender words"),
            (
                "education",
                ("Master's degree", "Doctorate"),
                "education_level",
                "values: education_level words",
            ),
            ("job_title", ("nurse", "electrician"), "occupation", "values: occupation words"),
            (
                "nationality",
                ("France", "Brazil", "Japan"),
                "nationality",
                "values: nationality words",
            ),
            ("lat", (51.507351, -33.86882, 40.712776), "geo_coordinates", "values: -180 to 180"),
            ("age", (34, 51, 27), "age", "values: 0 to 120"),
            (
                "lat",
                (51.507351, "NaN", -33.86882, "n/a", float("nan"), 40.712776),
                "geo_coordinates",
                "values: -180 to 180",
            ),
            ("lat", (5e-05, 51.507351, -33.86882), "geo_coordinates", "values: -180 to 180"),
            ("age", (34, None, "unknown", 51), "age", "values: 0 to 120"),
        ],
        ids=[
            "letters",
            "education",
            "occupation",
            "nationality",
            "coordinates",
            "ages",
            "coordinates-with-fillers",
            "coordinates-with-an-exponent",
            "ages-with-fillers",
        ],
    )
    def test_values_back_the_entity_the_name_signals(
        self,
        name: str,
        values: tuple[object, ...],
        entity: str,
        detail: str,
    ) -> None:
        signals = names().assess(Field(("export", name), values))

        assert Signal(entity, 0.2, "names:en", detail) in signals

    @pytest.mark.parametrize(
        "values",
        [(10, 20, 30, 40, "female"), (101, 102, 103, 104, "Asian")],
    )
    def test_one_listed_word_among_other_values_gives_nothing(
        self,
        values: tuple[object, ...],
    ) -> None:
        assert names().assess(Field(("export", "c3"), values)) == []

    @pytest.mark.parametrize(
        ("name", "values"),
        [
            ("country", ("France", "Brazil", "Japan")),
            ("lat", (51.5, 1990.25, 40.712776)),
            ("age", (1990, 2001)),
            ("gender", ("cat", "dog")),
        ],
    )
    def test_values_that_do_not_fit_back_nothing(
        self,
        name: str,
        values: tuple[object, ...],
    ) -> None:
        signals = names().assess(Field(("export", name), values))

        assert not any(s.detail.startswith("values:") for s in signals)

    def test_a_country_column_of_country_names_gets_no_verdict(self) -> None:
        field = Field(("export", "country"), ("France", "Brazil", "Japan"))

        assert Scanner().classify([field])[0].entity is None

    def test_a_named_category_of_listed_words_gets_its_entity(self) -> None:
        verdicts = Scanner().classify(
            [
                Field(("export", "highest_education"), ("Master's degree", "Secondary school")),
                Field(("export", "job_title"), ("nurse", "electrician", "accountant")),
                Field(("export", "nationality"), ("France", "Brazil", "Japan")),
            ],
        )

        assert [v.entity for v in verdicts] == ["education_level", "occupation", "nationality"]

    def test_coordinates_score_no_lower_with_the_range_than_the_name_alone(self) -> None:
        bare, ranged = Scanner().classify(
            [
                Field(("export", "lat")),
                Field(("places", "lat"), (51.507351, -33.86882, 40.712776)),
            ],
        )

        assert ranged.entity == bare.entity == "geo_coordinates"
        assert ranged.score >= bare.score

    def test_value_lists_and_ranges_come_from_the_pack(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(
            'language = "xx"\nfillers = ["neznamy"]\n\n'
            '[[rules]]\nentity = "pin"\ntier = "strong"\ntokens = ["pin"]\n\n'
            '[[values]]\nentity = "occupation"\nsource = "here"\nwords = ["kovac"]\n'
            'also = ["ucitel"]\n\n'
            '[[ranges]]\nentity = "pin"\nlow = 0\nhigh = 9999\ndecimals = 0\n',
            encoding="utf-8",
        )
        detector = FieldNames(pack)

        assert detector.entities == frozenset({"pin", "occupation"})
        assert positive(detector.assess(Field(("x",), ("kovac", "ucitel", "neznamy")))) == {
            "occupation",
        }
        assert positive(detector.assess(Field(("x",), ("ucitel",)))) == set()
        assert total(detector.assess(Field(("pin",), (1234, 42))), "pin") == pytest.approx(1.1)


class TestGluedAbbreviatedAndNumberedNames:
    @pytest.mark.parametrize(
        ("name", "entity"),
        [
            ("givenname", "person_name"),
            ("surname", "person_name"),
            ("birthdate", "date_of_birth"),
            ("zipcode", "postal_code"),
            ("patientage", "age"),
            ("cust_nm", "person_name"),
            ("emp_name", "person_name"),
            ("addr", "postal_address"),
            ("pwd", "password"),
            ("street_2", "postal_address"),
            ("addr_line_3", "postal_address"),
            ("Emergency Contact", "person_name"),
            ("Full Legal Name", "person_name"),
            ("emergency_contact_no", "phone_number"),
            ("phone_nbr", "phone_number"),
            ("fax_nbr", "phone_number"),
            ("licence_plate_no", "vehicle_identifier"),
            ("cvc_code", "card_security_code"),
        ],
    )
    def test_the_name_gives_the_verdict(self, name: str, entity: str) -> None:
        (verdict,) = Scanner().classify([Field(("orders", name))])

        assert verdict.entity == entity

    @pytest.mark.parametrize("name", ["modified_by", "owner_login"])
    def test_an_audit_or_account_column_of_handles_holds_usernames(self, name: str) -> None:
        (verdict,) = Scanner().classify([Field(("orders", name), ("jdoe", "asmith", "kwong"))])

        assert verdict.entity == "username"

    @pytest.mark.parametrize(
        "name",
        [
            "filename",
            "company_name",
            "academic_year_code",
            "postage",
            "lineage",
            "online",
            "parentage",
            "personage",
            "clientage",
            "phone_code",
            "recipient_no",
            "member_no",
        ],
    )
    def test_a_veto_or_a_word_that_only_looks_glued_gives_no_verdict(self, name: str) -> None:
        (verdict,) = Scanner().classify([Field(("orders", name))])

        assert verdict.entity is None

    def test_a_name_read_as_written_wins_over_its_abbreviation(self) -> None:
        assert positive(names().assess(field("remote_addr"))) == {"ip_address"}

    @pytest.mark.parametrize(
        ("name", "entity"),
        [("gender_cd", "gender"), ("race_code", "ethnicity"), ("education_num", "education_level")],
    )
    def test_a_coded_category_is_read_as_its_category(self, name: str, entity: str) -> None:
        assert positive(names().assess(field(name))) == {entity}


class TestPortedFaithfully:
    @pytest.mark.parametrize(("name", "entity"), sorted(HAND_LABELLED.items()))
    def test_a_labelled_name_signals_its_entity(self, name: str, entity: str) -> None:
        assert entity in positive(names().assess(field(name)))

    @pytest.mark.parametrize("name", ORDINARY)
    def test_an_ordinary_name_signals_nothing(self, name: str) -> None:
        assert positive(names().assess(field(name))) == set()


class TestTheDetector:
    def test_its_signals_hold_however_many_names_it_has_seen(self) -> None:
        detector = names()
        first = detector.assess(field("first_name"))

        for index in range(70_000):
            detector.assess(field(f"column_{index}"))

        assert detector.assess(field("first_name")) == first

    def test_a_scanner_holding_it_survives_pickling(self) -> None:
        scanner = Scanner()
        detector = scanner.detectors[0]
        assert isinstance(detector, FieldNames)
        seen = Field(path=("observatory", "zz_shelf_label"))
        first = Field(path=("people", "first_name"))
        detector.assess(seen)
        detector.assess(first)

        dumped = pickle.dumps(scanner)
        copied = pickle.loads(dumped)

        assert b"zz_shelf_label" not in dumped
        assert [d.name for d in copied.detectors if isinstance(d, FieldDetector)] == ["names:en"]
        assert copied.detectors[0].assess(first) == detector.assess(first)
