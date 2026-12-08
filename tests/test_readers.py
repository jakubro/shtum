"""Readers turn configuration, dumps, spreadsheets, XML, notebooks and archives into fields."""

from __future__ import annotations

import gzip
import io
import json
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from shtum import Scanner, readers
from shtum.cli import main
from shtum.readers import Document, read


SSN = "529-31-4417"
PASSWORD = "pass" + "word"


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    """The command's exit code, standard output and standard error."""

    code = main(list(argv))
    captured = capsys.readouterr()

    return code, captured.out, captured.err


def locations(out: str) -> list[str]:
    """The LOCATION column of the command's report."""

    return [line.split()[0] for line in out.splitlines()[1:-1]]


def fields(documents: list[Document]) -> dict[tuple[str, ...], tuple[object, ...]]:
    """Every field of the documents, by path."""

    return {field.path: tuple(field.values) for d in documents for field in d.fields}


def xlsx(rows: list[list[str]]) -> bytes:
    """A one-sheet workbook of inline strings, written by hand so no writer is needed."""

    cells = "".join(
        "<row>"
        + "".join(f'<c t="inlineStr"><is><t>{value}</t></is></c>' for value in row)
        + "</row>"
        for row in rows
    )
    parts = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="People" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>"
        ),
        "xl/worksheets/sheet1.xml": (
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"<sheetData>{cells}</sheetData></worksheet>"
        ),
    }
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in parts.items():
            archive.writestr(name, content)

    return buffer.getvalue()


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A working folder outside any git repository."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))

    return tmp_path


class TestConfiguration:
    def test_yaml_is_read_by_dotted_key(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "values.yaml").write_text(
            "db:\n  password: orange river lamp 42\n  user: ana.ruiz@mail.test\n",
            encoding="utf-8",
        )

        code, out, _ = run(capsys, "scan", "values.yaml")

        assert code == 1
        assert locations(out) == ["values.yaml:db.password", "values.yaml:db.user"]

    def test_the_public_reader_gives_the_fields_the_command_scans(self, folder: Path) -> None:
        (folder / "values.yaml").write_text(
            "db:\n  password: orange river lamp 42\n  user: ana.ruiz@mail.test\n---\nport: 5432\n",
            encoding="utf-8",
        )

        assert fields(read("values.yaml")) == {
            ("values", "db", "password"): ("orange river lamp 42",),
            ("values", "db", "user"): ("ana.ruiz@mail.test",),
            ("values", "port"): (5432,),
        }

    def test_a_dotenv_file_gives_one_field_per_key(self, folder: Path) -> None:
        (folder / ".env").write_text(
            f'# local settings\nDB_{PASSWORD.upper()}=hunter-22-x\nexport API_HOST="db.example.test"\nEMPTY=\n',
            encoding="utf-8",
        )

        assert fields(read(".env")) == {
            (".env", f"DB_{PASSWORD.upper()}"): ("hunter-22-x",),
            (".env", "API_HOST"): ("db.example.test",),
            (".env", "EMPTY"): (),
        }

    def test_toml_ini_and_properties_are_read_by_key(self, folder: Path) -> None:
        (folder / "app.toml").write_text('[owner]\nemail = "li.wei@mail.test"\n', encoding="utf-8")
        (folder / "app.ini").write_text(
            "[smtp]\nuser = ops\npassword = violet canyon\n",
            encoding="utf-8",
        )
        (folder / "app.properties").write_text(
            "mail.from=omar@mail.test\nmail.name = Omar \\\n  Haddad\n! a comment\n",
            encoding="utf-8",
        )

        assert fields(read("app.toml")) == {("app", "owner", "email"): ("li.wei@mail.test",)}
        assert fields(read("app.ini")) == {
            ("app", "smtp", "user"): ("ops",),
            ("app", "smtp", PASSWORD): ("violet canyon",),
        }
        assert fields(read("app.properties")) == {
            ("app", "mail.from"): ("omar@mail.test",),
            ("app", "mail.name"): ("Omar Haddad",),
        }


class TestDumps:
    def test_an_insert_gives_one_field_per_table_column(self, folder: Path) -> None:
        (folder / "dump.sql").write_text(
            "INSERT INTO customers (email, ssn) VALUES\n"
            f"  ('ana.ruiz@mail.test', '{SSN}'),\n  ('o''brien@mail.test', NULL);\n",
            encoding="utf-8",
        )

        assert fields(read("dump.sql")) == {
            ("dump", "customers", "email"): ("ana.ruiz@mail.test", "o'brien@mail.test"),
            ("dump", "customers", "ssn"): (SSN,),
        }

    def test_a_copy_block_gives_the_same(self, folder: Path) -> None:
        (folder / "dump.sql").write_text(
            "COPY public.customers (email, ssn) FROM stdin;\n"
            f"ana.ruiz@mail.test\t{SSN}\nli.wei@mail.test\t\\N\n\\.\n",
            encoding="utf-8",
        )

        assert fields(read("dump.sql")) == {
            ("dump", "customers", "email"): ("ana.ruiz@mail.test", "li.wei@mail.test"),
            ("dump", "customers", "ssn"): (SSN,),
        }

    def test_the_command_reports_a_dump_by_table_column(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "dump.sql").write_text(
            "INSERT INTO customers (email, ssn) VALUES "
            f"('ana.ruiz@mail.test', '{SSN}'), ('li.wei@mail.test', '{SSN[:-1]}8');\n",
            encoding="utf-8",
        )

        code, out, _ = run(capsys, "scan", "dump.sql")

        assert code == 1
        assert "dump.sql:customers.ssn" in locations(out)


class TestSpreadsheets:
    def test_a_workbook_gives_one_field_per_sheet_column(self, folder: Path) -> None:
        (folder / "report.xlsx").write_bytes(
            xlsx([["email", "plan"], ["ana.ruiz@mail.test", "pro"], ["li.wei@mail.test", "free"]]),
        )

        assert fields(read("report.xlsx")) == {
            ("report", "People", "email"): ("ana.ruiz@mail.test", "li.wei@mail.test"),
            ("report", "People", "plan"): ("pro", "free"),
        }

    @pytest.mark.parametrize(
        ("name", "module", "extra"),
        [("report.xlsx", "python_calamine", "xlsx"), ("values.yaml", "ruamel.yaml", "yaml")],
    )
    def test_a_format_without_its_extra_names_the_extra(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
        name: str,
        module: str,
        extra: str,
    ) -> None:
        (folder / name).write_bytes(xlsx([["a"]]) if name.endswith("xlsx") else b"a: 1\n")
        monkeypatch.setitem(sys.modules, module, None)

        code, _, err = run(capsys, "scan", name)

        assert code == 2
        assert f"pip install shtum[{extra}]" in err


class TestXml:
    def test_xml_is_read_by_element_path(self, folder: Path) -> None:
        (folder / "feed.xml").write_text(
            '<feed><person id="7"><email>ana.ruiz@mail.test</email></person>'
            "<person><email>li.wei@mail.test</email></person></feed>",
            encoding="utf-8",
        )

        assert fields(read("feed.xml")) == {
            ("feed", "feed", "person", "@id"): ("7",),
            ("feed", "feed", "person", "email"): ("ana.ruiz@mail.test", "li.wei@mail.test"),
        }

    def test_an_entity_expansion_bomb_is_refused(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        entities = "".join(f'<!ENTITY lol{i} "{f"&lol{i - 1};" * 10}">' for i in range(1, 10))
        (folder / "bomb.xml").write_text(
            f'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol0 "lol">{entities}]><lolz>&lol9;</lolz>',
            encoding="utf-8",
        )

        code, _, err = run(capsys, "scan", "bomb.xml")

        assert code == 2
        assert "bomb.xml" in err


class TestNotebooks:
    def test_cells_and_their_text_outputs_are_scanned_and_images_skipped(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        notebook = {
            "cells": [
                {"cell_type": "markdown", "source": ["# Notes\n", "no data here\n"]},
                {
                    "cell_type": "code",
                    "source": ["print(contact)\n"],
                    "outputs": [
                        {"output_type": "stream", "text": ["reach ana.ruiz@mail.test today\n"]},
                        {"output_type": "display_data", "data": {"image/png": "aGVsbG8gYW5h"}},
                    ],
                },
            ],
        }
        (folder / "analysis.ipynb").write_text(json.dumps(notebook), encoding="utf-8")

        _, out, _ = run(capsys, "scan", "analysis.ipynb")

        assert locations(out) == ["analysis.ipynb:cell-2:2:7"]
        assert [d.name for d in read("analysis.ipynb")] == [
            "analysis.ipynb:cell-1",
            "analysis.ipynb:cell-2",
        ]


class TestArchives:
    def test_a_zip_member_is_located_inside_its_archive(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        with zipfile.ZipFile(folder / "exports.zip", "w") as archive:
            archive.writestr(
                "people.csv",
                "email,plan\nana.ruiz@mail.test,pro\nli.wei@mail.test,free\n",
            )

        _, out, _ = run(capsys, "scan", "exports.zip")

        assert locations(out) == ["exports.zip:people.csv:email"]

    def test_tar_and_gzip_members_are_read_too(self, folder: Path) -> None:
        member = b"email\nana.ruiz@mail.test\n"
        (folder / "people.csv.gz").write_bytes(gzip.compress(member))

        with tarfile.open(folder / "exports.tar.gz", "w:gz") as archive:
            info = tarfile.TarInfo("dir/people.csv")
            info.size = len(member)
            archive.addfile(info, io.BytesIO(member))

        assert [d.name for d in read("people.csv.gz")] == ["people.csv.gz:people.csv"]
        assert [d.name for d in read("exports.tar.gz")] == ["exports.tar.gz:dir/people.csv"]

    def test_a_member_decompressing_past_the_limit_is_refused(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(readers, "MAX_MEMBER", 1000)

        with zipfile.ZipFile(folder / "bomb.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("zeros.txt", "0" * 5000)

        code, _, err = run(capsys, "scan", "bomb.zip")

        assert code == 2
        assert "bomb.zip" in err

    def test_archives_nested_too_deep_are_refused(self, folder: Path) -> None:
        content = b"email\nana.ruiz@mail.test\n"
        name = "people.csv"

        for depth in range(4):
            buffer = io.BytesIO()

            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr(name, content)

            content, name = buffer.getvalue(), f"level{depth}.zip"

        (folder / "deep.zip").write_bytes(content)

        with pytest.raises(ValueError, match=r"\b3\b"):
            read("deep.zip")

    def test_a_binary_member_gives_no_document(self, folder: Path) -> None:
        with zipfile.ZipFile(folder / "mixed.zip", "w") as archive:
            archive.writestr("blob.bin", bytes(range(256)))
            archive.writestr("notes.txt", "hello")

        assert [d.name for d in read("mixed.zip")] == ["mixed.zip:notes.txt"]


def test_every_field_the_reader_gives_is_classified_alike(folder: Path) -> None:
    (folder / "values.yaml").write_text("owner:\n  email: ana.ruiz@mail.test\n", encoding="utf-8")
    (verdict,) = Scanner().classify(list(read("values.yaml")[0].fields))

    assert (verdict.path, verdict.entity) == (("values", "owner", "email"), "email_address")
