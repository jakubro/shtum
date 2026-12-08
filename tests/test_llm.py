"""A local model settles only the fields whose evidence disagrees, and its absence changes nothing.

The model is a stub server on the loopback interface; every value is invented.
"""

from __future__ import annotations

import json
import random
import re
import socket
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

import pytest

from shtum import Adjudicator, Field, FieldVerdict, Scanner, Signal, Support, Taxonomy
from shtum.classify import Calibration
from shtum.extras.llm import LocalModel
from .eval._synthetic import _api_key, _jwt, _private_key


pytestmark = pytest.mark.allow_hosts(["127.0.0.1", "::1"])

Answer = Callable[[dict[str, Any]], str]


class Stub:
    """A chat completions endpoint on 127.0.0.1 that records each request and answers it."""

    def __init__(self, answer: Answer) -> None:
        self.requests: list[dict[str, Any]] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.requests.append({"path": self.path, **body})
                content = answer(body)
                payload = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format: str, *args: object) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        """The API base the stub serves."""

        return f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def questions(self) -> list[str]:
        """The user message of each request, in order."""

        return [str(r["messages"][1]["content"]) for r in self.requests]

    def close(self) -> None:
        """Stop serving and close the listening socket."""

        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def stub() -> Iterator[Stub]:
    """A stub that always picks `email_address`."""

    server = Stub(lambda body: json.dumps({"entity": "email_address"}))

    yield server

    server.close()


def emails(count: int) -> tuple[str, ...]:
    """`count` distinct invented addresses under a reserved domain."""

    return tuple(f"member{index}@example.org" for index in range(count))


def phones(count: int) -> tuple[str, ...]:
    """`count` distinct numbers in the reserved 555-01 range."""

    return tuple(f"+1 202 555 01{index:02d}" for index in range(count))


def fields() -> list[Field]:
    """Two clear fields and one whose name says phone while its values are email addresses."""

    return [
        Field(("crm", "people", "email"), emails(8), "varchar(80)"),
        Field(("crm", "people", "phone"), emails(6), "varchar(40)", "how to reach them"),
        Field(("crm", "people", "mobile"), phones(5)),
    ]


def closed_port() -> int:
    """A loopback port nothing listens on."""

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))

        return probe.getsockname()[1]


def plain(items: Sequence[Field]) -> list[FieldVerdict]:
    """The deterministic verdicts."""

    return Scanner().classify(list(items))


class TestOnlyDisagreements:
    def test_only_the_conflicting_field_reaches_the_model(self, stub: Stub) -> None:
        model = LocalModel(stub.url)
        Scanner(adjudicator=model).classify(fields())

        assert model.asked == 1
        assert [question.splitlines()[0] for question in stub.questions()] == ["Field: phone"]

    def test_fields_the_evidence_settles_never_reach_the_model(self, stub: Stub) -> None:
        model = LocalModel(stub.url)
        clear = [fields()[0], fields()[2], Field(("crm", "people", "notes"), ("call back", "ok"))]
        verdicts = Scanner(adjudicator=model).classify(clear)

        assert (model.asked, stub.requests) == (0, [])
        assert verdicts == plain(clear)


class Naming:
    """A field detector naming two caller entities at the scores it is given."""

    name = "naming"
    entities = frozenset({"alpha_code", "beta_code"})

    def __init__(self, alpha: float, beta: float) -> None:
        self.scores = {"alpha_code": alpha, "beta_code": beta}

    def assess(self, field: Field, siblings: Sequence[Field]) -> list[Signal]:
        """One signal per entity."""

        return [Signal(entity, score, self.name, "") for entity, score in self.scores.items()]


ALPHA_BETA = Taxonomy().extend("alpha_code", ["personal"]).extend("beta_code", ["personal"])


class Recorder:
    """An adjudicator that records the candidates it is asked about and settles nothing."""

    name = "recorder"
    limit = None

    def __init__(self) -> None:
        self.candidates: list[tuple[str, ...]] = []

    def settle(self, field: Field, siblings: Sequence[Field], candidates: Sequence[str]) -> None:
        """Record `candidates`."""

        self.candidates.append(tuple(candidates))


class Answering:
    """An adjudicator that gives one answer to every field and records the candidates offered."""

    name = "llm"
    limit = None

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.candidates: list[tuple[str, ...]] = []

    def settle(self, field: Field, siblings: Sequence[Field], candidates: Sequence[str]) -> str:
        """Record `candidates` and give the answer."""

        self.candidates.append(tuple(candidates))

        return self.answer


class TestContext:
    def test_the_model_reads_the_name_siblings_type_and_a_bounded_sample(self, stub: Stub) -> None:
        long = "x" * 200 + "@example.org"
        target = Field(("crm", "people", "phone"), (*emails(6), long, None, "  "), "varchar(40)")
        siblings = [Field(("crm", "people", name)) for name in ("email", "first_name", "city")]
        Scanner(adjudicator=LocalModel(stub.url, values=4)).classify([target, *siblings])
        (question,) = stub.questions()
        lines = question.splitlines()
        sample = json.loads(lines[5].removeprefix("Sample values: "))

        assert lines[:5] == [
            "Field: phone",
            "Table: crm.people",
            "Fields beside it: email, first_name, city",
            "Type: varchar(40)",
            "Description: -",
        ]
        assert sample == list(emails(4))
        assert lines[6:] == [
            "Candidates:",
            "- phone_number: A telephone or fax number.",
            "- email_address: An email address.",
            "- contact: A means of reaching a person. A group covering phone_number, email_address.",
            "- none: none of the above",
        ]

    def test_a_long_value_is_cut_and_blank_values_are_left_out(self, stub: Stub) -> None:
        long = "y" * 200 + "@example.org"
        target = Field(("crm", "people", "phone"), (long, *emails(6), "  "))
        Scanner(adjudicator=LocalModel(stub.url)).classify([target])
        sample = json.loads(stub.questions()[0].splitlines()[5].removeprefix("Sample values: "))

        assert sample == ["y" * 80, *emails(6)]

    def test_bytes_values_are_read_as_text(self, stub: Stub) -> None:
        values = (*emails(5), b"ana.ruiz@example.org", bytearray(b"\xff@example.org"))
        Scanner(adjudicator=LocalModel(stub.url)).classify(
            [Field(("crm", "people", "phone"), values)],
        )
        sample = json.loads(stub.questions()[0].splitlines()[5].removeprefix("Sample values: "))

        assert sample[-2:] == ["ana.ruiz@example.org", "\ufffd@example.org"]

    @pytest.mark.parametrize(
        ("detectors", "taxonomy", "targets", "offered"),
        [
            pytest.param(
                None,
                None,
                fields(),
                ["phone_number", "email_address", "contact", "none"],
                id="built-in entities",
            ),
            pytest.param(
                [Naming(0.6, 0.6)],
                ALPHA_BETA,
                [Field(("crm", "people", "code"))],
                ["alpha_code", "beta_code", "personal", "none"],
                id="a caller's own entities",
            ),
        ],
    )
    def test_the_answer_is_constrained_to_the_candidates_or_none(
        self,
        stub: Stub,
        detectors: list[Naming] | None,
        taxonomy: Taxonomy | None,
        targets: list[Field],
        offered: list[str],
    ) -> None:
        Scanner(detectors, taxonomy=taxonomy, adjudicator=LocalModel(stub.url, "qwen")).classify(
            targets,
        )
        (request,) = stub.requests
        schema = request["response_format"]["json_schema"]["schema"]

        assert (request["path"], request["model"], request["temperature"]) == (
            "/v1/chat/completions",
            "qwen",
            0,
        )
        assert schema["properties"]["entity"]["enum"] == offered


class TestVerdictExplained:
    def test_the_models_choice_decides_and_joins_the_support(self, stub: Stub) -> None:
        before = plain(fields())[1]
        after = Scanner(adjudicator=LocalModel(stub.url)).classify(fields())[1]

        assert (before.entity, after.entity) == ("phone_number", "email_address")
        assert [s for s in after.support if s.detector.startswith("llm")] == [
            Support("llm:email_address", None, None, contribution=0.7),
        ]

    def test_a_verdict_fused_again_is_scored_on_the_adjudicated_curves(
        self,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        curves = Calibration(pooled=((0.0, 0.4), (9.0, 0.4)), adjudicated=((0.0, 0.9), (9.0, 0.9)))
        monkeypatch.setattr(Calibration, "shipped", classmethod(lambda cls: curves))
        after = Scanner(adjudicator=LocalModel(stub.url)).classify(fields())[1]

        assert (after.entity, after.score) == ("email_address", pytest.approx(0.9))

    def test_an_answer_naming_the_verdict_leaves_it_and_shows_in_its_support(self) -> None:
        server = Stub(lambda body: json.dumps({"entity": "phone_number"}))

        try:
            after = Scanner(adjudicator=LocalModel(server.url)).classify(fields())[1]
        finally:
            server.close()

        before = plain(fields())[1]

        assert before.entity == "phone_number"
        assert after == replace(
            before,
            support=(*before.support, Support("llm:phone_number", None, None)),
        )

    def test_the_group_covering_both_candidates_is_offered_and_its_pick_shown(self) -> None:
        server = Stub(lambda body: json.dumps({"entity": "contact"}))

        try:
            after = Scanner(adjudicator=LocalModel(server.url)).classify(fields())[1]
        finally:
            server.close()

        (request,) = server.requests

        assert request["response_format"]["json_schema"]["schema"]["properties"]["entity"][
            "enum"
        ] == ["phone_number", "email_address", "contact", "none"]
        assert Support("llm:contact", None, None) in after.support

    def test_none_of_the_candidates_leaves_the_verdict_as_it_is(self) -> None:
        server = Stub(lambda body: json.dumps({"entity": "none"}))
        model = LocalModel(server.url)

        try:
            verdicts = Scanner(adjudicator=model).classify(fields())
        finally:
            server.close()

        deterministic = plain(fields())

        assert [v.entity for v in verdicts] == [v.entity for v in deterministic]
        assert [v.score for v in verdicts] == [v.score for v in deterministic]
        assert verdicts[1].support == (*deterministic[1].support, Support("llm:none", None, None))
        assert (model.asked, model.unparseable) == (1, 0)


class TestUnavailable:
    def test_a_model_that_does_not_answer_leaves_the_verdicts_and_warns_once(self) -> None:
        model = LocalModel(f"http://127.0.0.1:{closed_port()}/v1", timeout=5)
        twice = [*fields(), Field(("crm", "leads", "phone"), emails(4))]

        with pytest.warns(RuntimeWarning) as caught:
            verdicts = Scanner(adjudicator=model).classify(twice)

        warned = [w for w in caught if w.category is RuntimeWarning]

        assert verdicts == plain(twice)
        assert len(warned) == 1
        assert "'llm'" in str(warned[0].message)
        assert "Connection refused" in str(warned[0].message)
        assert model.asked == 1

    @pytest.mark.parametrize(
        ("reply", "cause"),
        [
            (b"not http at all\r\n\r\n", "BadStatusLine"),
            (b'HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n{"choices"', "IncompleteRead"),
            (b"HTTP/1.1 200 OK\r\nX-Pad: " + b"x" * 70000 + b"\r\n\r\n", "LineTooLong"),
        ],
        ids=["not http", "cut short", "header too long"],
    )
    def test_a_broken_http_reply_leaves_the_verdicts_and_warns_once(
        self,
        reply: bytes,
        cause: str,
    ) -> None:
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()

        def answer() -> None:
            connection, _ = listener.accept()
            request = b""

            while b"\r\n\r\n" not in request:
                request += connection.recv(65536)

            head, _, body = request.partition(b"\r\n\r\n")
            length = int(head.lower().split(b"content-length:")[1].split(b"\r\n")[0])

            while len(body) < length:
                body += connection.recv(65536)

            connection.sendall(reply)
            connection.close()

        threading.Thread(target=answer, daemon=True).start()
        model = LocalModel(f"http://127.0.0.1:{listener.getsockname()[1]}/v1", timeout=5)

        try:
            with pytest.warns(RuntimeWarning) as caught:
                verdicts = Scanner(adjudicator=model).classify(fields())
        finally:
            listener.close()

        warned = [w for w in caught if w.category is RuntimeWarning]

        assert verdicts == plain(fields())
        assert len(warned) == 1
        assert cause in str(warned[0].message)


class TestUnparseable:
    @pytest.mark.parametrize(
        "content",
        ["not json", json.dumps({"entity": "postal_code"}), json.dumps(["email_address"]), "{}"],
    )
    def test_an_answer_off_format_leaves_the_verdict_and_is_counted(self, content: str) -> None:
        server = Stub(lambda body: content)
        model = LocalModel(server.url)

        try:
            verdicts = Scanner(adjudicator=model).classify(fields())
        finally:
            server.close()

        assert verdicts == plain(fields())
        assert (model.asked, model.unparseable) == (1, 1)


class TestBounded:
    def test_no_more_fields_than_the_limit_reach_the_model(self, stub: Stub) -> None:
        many = [Field(("crm", f"table{index}", "phone"), emails(5)) for index in range(4)]
        model = LocalModel(stub.url, limit=2)
        verdicts = Scanner(adjudicator=model).classify(many)

        assert (model.asked, len(stub.requests)) == (2, 2)
        assert [v.entity for v in verdicts] == [
            "email_address",
            "email_address",
            "phone_number",
            "phone_number",
        ]

        Scanner(adjudicator=model).classify(many)

        assert len(stub.requests) == 4


class TestLocalOnly:
    def test_a_configured_proxy_is_not_used(
        self,
        stub: Stub,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{closed_port()}")
        monkeypatch.setenv("HTTP_PROXY", f"http://127.0.0.1:{closed_port()}")
        monkeypatch.delenv("no_proxy", raising=False)
        monkeypatch.delenv("NO_PROXY", raising=False)
        Scanner(adjudicator=LocalModel(stub.url)).classify(fields())

        assert len(stub.requests) == 1

    @pytest.mark.parametrize(("limit", "values"), [(-1, 10), (5, -1)])
    def test_a_negative_limit_or_sample_is_refused(self, limit: int, values: int) -> None:
        with pytest.raises(ValueError, match="-1"):
            LocalModel(limit=limit, values=values)


class TestContract:
    def test_an_object_that_is_not_an_adjudicator_is_refused(self) -> None:
        stranger = object()

        with pytest.raises(TypeError, match=re.escape(repr(stranger))):
            Scanner(adjudicator=cast("Adjudicator", stranger))

    def test_a_choice_outside_the_candidates_is_refused(self) -> None:
        class Wayward:
            name = "wayward"
            limit = None

            def settle(
                self,
                field: Field,
                siblings: Sequence[Field],
                candidates: Sequence[str],
            ) -> str:
                return "postal_code"

        with pytest.raises(ValueError) as error:
            Scanner(adjudicator=Wayward()).classify(fields())

        assert "'wayward'" in str(error.value)
        assert "'postal_code'" in str(error.value)


@pytest.mark.parametrize(
    ("alpha", "beta", "asked"),
    [(0.6, 0.6, [("alpha_code", "beta_code", "personal")]), (0.9, 0.3, [])],
    ids=["scoring alike", "far apart"],
)
def test_two_unrelated_candidates_reach_the_model_only_when_they_score_alike(
    alpha: float,
    beta: float,
    asked: list[tuple[str, ...]],
) -> None:
    recorder = Recorder()
    scanner = Scanner([Naming(alpha, beta)], taxonomy=ALPHA_BETA, adjudicator=recorder)
    scanner.classify([Field(("crm", "people", "code"))])

    assert recorder.candidates == asked


def test_a_verdict_fused_again_to_nothing_leaves_the_deterministic_one(
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nothing = Calibration(pooled=((0.0, 0.4), (9.0, 0.4)), adjudicated=((0.0, 0.0), (9.0, 0.0)))
    monkeypatch.setattr(Calibration, "shipped", classmethod(lambda cls: nothing))
    after = Scanner(adjudicator=LocalModel(stub.url)).classify(fields())[1]
    before = plain(fields())[1]

    assert after == replace(
        before,
        support=(*before.support, Support("llm:email_address", None, None)),
    )


def group_pick_cases() -> list[Any]:
    """A field, the model's pick, the candidates it is offered and where the verdict may end."""

    key_rng, auth_rng = random.Random(1), random.Random(5)
    cars = (
        *(f"10.0.{n}.17" for n in range(6)),
        *(f"02:1a:2b:3c:4d:{n:02x}" for n in range(6)),
    )
    ips_and_macs = (
        *(f"10.0.{n}.17" for n in range(5)),
        *(f"02:1a:2b:3c:4d:{n:02x}" for n in range(5)),
    )
    secrets = (*(_private_key(key_rng) for _ in range(3)), *phones(10))
    keys = (
        *(_jwt(auth_rng) for _ in range(5)),
        *(_api_key(auth_rng) for _ in range(5)),
    )
    return [
        pytest.param(
            Field(("crm", "people", "full_name"), (*phones(8), "10.0.4.17")),
            "personal",
            ("phone_number", "person_name", "personal"),
            (None, "phone_number", "person_name", "personal"),
            False,
            id="a group pick raises no entity the model was not shown",
        ),
        pytest.param(
            Field(("crm", "cars", "license_plate"), cars),
            "personal",
            ("vehicle_identifier", "mac_address", "personal"),
            (None, "vehicle_identifier", "mac_address", "personal"),
            True,
            id="a group pick ends on no entity under it the model did not see",
        ),
        pytest.param(
            Field(("crm", "users", "password"), secrets),
            "credential",
            ("password", "private_key", "credential"),
            ("password", "private_key", "credential"),
            True,
            id="a group pick ends on an offered candidate or the deterministic verdict",
        ),
        pytest.param(
            Field(("crm", "people", "email"), ips_and_macs),
            "mac_address",
            ("mac_address", "email_address", "personal"),
            ("online_identifier",),
            False,
            id="an entity pick fused again onto a group it was not offered keeps that verdict",
        ),
        pytest.param(
            Field(("crm", "people", "phone"), (*emails(6), *phones(4))),
            "email_address",
            ("phone_number", "email_address", "contact"),
            ("email_address",),
            False,
            id="a picked entity holding most of a group's values stays above it",
        ),
        pytest.param(
            Field(("crm", "users", "auth"), keys),
            "credential",
            None,
            ("credential",),
            False,
            id="a credential pick stands over the keys under it",
        ),
    ]


@pytest.mark.parametrize(("target", "pick", "offered", "ends", "frozen"), group_pick_cases())
def test_a_pick_of_a_group_ends_on_what_the_model_was_shown_or_the_deterministic_verdict(
    target: Field,
    pick: str,
    offered: tuple[str, ...] | None,
    ends: tuple[str | None, ...],
    frozen: bool,
    request: pytest.FixtureRequest,
) -> None:
    if frozen:
        request.getfixturevalue("frozen_calibration")

    answering = Answering(pick)
    verdict = Scanner(adjudicator=answering).classify([target])[0]

    assert answering.candidates[0] == offered if offered else answering.candidates[0][-1] == pick
    assert verdict.entity in ends


@pytest.mark.parametrize(
    ("url", "refused"),
    [
        ("http://example.org/v1", True),
        ("https://10.0.0.5:8080/v1", True),
        ("http://192.168.1.20/v1", True),
        ("ftp://127.0.0.1/v1", True),
        ("http://127.0.0.1.example.org/v1", True),
        ("http://localhost:11434/v1", False),
        ("http://127.0.0.2:8080/v1", False),
        ("https://[::1]:8443/v1", False),
    ],
)
def test_only_an_endpoint_on_this_machine_is_accepted(url: str, refused: bool) -> None:
    if refused:
        with pytest.raises(ValueError, match=re.escape(url)):
            LocalModel(url)
    else:
        LocalModel(url)
