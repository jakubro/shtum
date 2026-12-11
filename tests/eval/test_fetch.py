"""The public dataset is used only as this fetch script converted it from the pinned file."""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import urllib.request
from pathlib import Path
from typing import Any, ClassVar

import pytest

from ._harness import fetch_script


NAME = "nemotron-pii"


def plant_cache(root: Path, **provenance: object) -> Path:
    """A converted dataset in the cache under `root`, with the given provenance."""

    directory = root / NAME
    directory.mkdir(parents=True)
    (directory / "strings.jsonl").write_text('{"text": "ok", "spans": []}\n', encoding="utf-8")
    (directory / "provenance.json").write_text(json.dumps(provenance), encoding="utf-8")

    return directory / "strings.jsonl"


class TestCachedStrings:
    def test_a_conversion_by_this_script_from_the_pin_is_used(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        script = fetch_script()
        monkeypatch.setenv("SHTUM_DATA", str(tmp_path))
        pin = script.DATASETS[NAME].sha256
        strings = plant_cache(
            tmp_path,
            sha256=pin,
            converted_by=script.converter_fingerprint(),
            outputs={"strings": 1},
        )

        assert script.cached_strings(NAME) == strings


def provenance_cases() -> list[Any]:
    """Cached datasets the gate must refuse: each, with what is planted in the cache."""

    script = fetch_script()
    pin = script.DATASETS[NAME].sha256
    fingerprint = script.converter_fingerprint()

    written = {"sha256": pin, "converted_by": fingerprint, "outputs": {"strings": 1}}

    return [
        pytest.param({**written, "converted_by": "0" * 64}, None, id="another script version"),
        pytest.param({**written, "sha256": "0" * 64}, None, id="another pin"),
        pytest.param(
            {"sha256": pin, "converted_by": fingerprint},
            None,
            id="a provenance without outputs",
        ),
        pytest.param(None, None, id="a missing dataset"),
        pytest.param({}, "{not json", id="corrupt provenance"),
        pytest.param({}, "[1, 2]", id="provenance that is no object"),
    ]


@pytest.mark.parametrize(("planted", "provenance"), provenance_cases())
def test_a_cached_dataset_not_converted_by_this_script_from_the_pin_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    planted: dict[str, object] | None,
    provenance: str | None,
) -> None:
    monkeypatch.setenv("SHTUM_DATA", str(tmp_path))

    if planted is not None:
        plant_cache(tmp_path, **planted)

    if provenance is not None:
        (tmp_path / NAME / "provenance.json").write_text(provenance, encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="just fetch-data"):
        fetch_script().cached_strings(NAME)


def test_an_interrupted_conversion_leaves_no_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = fetch_script()
    monkeypatch.setenv("SHTUM_DATA", str(tmp_path / "cache"))
    plant_cache(
        tmp_path / "cache",
        sha256="0" * 64,
        converted_by=script.converter_fingerprint(),
        outputs={"strings": 1},
    )
    source = tmp_path / "source.bin"
    source.write_bytes(b"labelled data")

    def stop(path: Path) -> tuple[list[object], dict[str, object]]:
        raise KeyboardInterrupt("conversion interrupted")

    dataset = dataclasses.replace(
        script.DATASETS[NAME],
        url=source.as_uri(),
        sha256=hashlib.sha256(b"labelled data").hexdigest(),
        convert=stop,
    )

    with pytest.raises(KeyboardInterrupt):
        script.fetch(NAME, dataset)

    assert not (tmp_path / "cache" / NAME / "provenance.json").exists()


class _Served(io.BytesIO):
    headers: ClassVar[dict[str, str]] = {}


class _Interrupted(_Served):
    def read(self, size: int | None = -1) -> bytes:
        if self.tell():
            raise OSError("connection reset")

        return super().read(4)


def test_an_interrupted_download_leaves_nothing_behind(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = fetch_script()
    monkeypatch.setenv("SHTUM_DATA", str(tmp_path))
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda url, timeout: _Interrupted(b"partial bytes"),
    )

    with pytest.raises(OSError, match="connection reset"):
        script.fetch(NAME, script.DATASETS[NAME])

    assert list((tmp_path / NAME).iterdir()) == []


def test_an_open_data_resource_served_off_its_pin_is_refused_and_not_kept(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda url, timeout: _Served(b"bytes the publisher changed"),
    )

    with pytest.raises(SystemExit, match="opendata-languages"):
        fetch_script().DATASETS["opendata-languages"].download(tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_piimb_keeps_the_english_documents_of_mapa_and_every_other_task_whole(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = fetch_script()
    monkeypatch.setenv("SHTUM_DATA", str(tmp_path / "cache"))
    sentences = [
        ("gretel", "en", "Ann Roe wrote.", [(0, 7)]),
        ("mapa-eur-lex", "en", "Hello Bo.", [(6, 8)]),
        ("mapa-eur-lex", "de", "Hallo Bo.", [(6, 8)]),
        ("ai4privacy-multi", "de", "Hallo Bo.", [(6, 8)]),
    ]
    served = "".join(
        json.dumps(
            {
                "task_name": task,
                "language": language,
                "text": text,
                "entities": [{"start": s, "end": e, "label": "NAME"} for s, e in spans],
            },
        )
        + "\n"
        for task, language, text, spans in sentences
    ).encode()
    source = tmp_path / "piimb.jsonl"
    source.write_bytes(served)
    dataset = dataclasses.replace(
        script.DATASETS["piimb"],
        url=source.as_uri(),
        sha256=hashlib.sha256(served).hexdigest(),
    )
    monkeypatch.setitem(script.DATASETS, "piimb", dataset)

    script.fetch("piimb", dataset)
    kept = script.cached_lines("piimb")
    provenance = json.loads((tmp_path / "cache" / "piimb" / "provenance.json").read_text("utf-8"))

    assert [(line["task"], line["language"], line["spans"]) for line in kept] == [
        ("gretel", "en", [[0, 7]]),
        ("mapa-eur-lex", "en", [[6, 8]]),
        ("ai4privacy-multi", "de", [[6, 8]]),
    ]
    assert provenance["dropped"]["mapa-eur-lex"]["languages"] == ["de"]
    assert provenance["dropped"]["mapa-eur-lex"]["sentences"] == 1
