"""Tests for scripts/set_slot.py, run against a live server of the platform."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

from scripts.set_slot import SetSlotError
from scripts.set_slot import connect
from scripts.set_slot import main
from wafer_space.projects.tests.factories import ProjectFactory
from wafer_space.shuttles.models import ShuttleSlot
from wafer_space.shuttles.tests.factories import ShuttleFactory

SCRIPT_BEARER = "test-set-slot-script-bearer"


@pytest.fixture
def platform(live_server, settings, monkeypatch):
    """A live platform with shuttle G880 (slots A1, B1) and project ABCD."""
    settings.SLOT_API_TOKEN_SHA256 = hashlib.sha256(SCRIPT_BEARER.encode()).hexdigest()
    monkeypatch.setenv("SLOT_API_TOKEN", SCRIPT_BEARER)
    shuttle = ShuttleFactory(name="G880")
    for column in range(2):
        ShuttleSlot.objects.create(
            shuttle=shuttle, row=0, column=column, slot_size="1x1"
        )
    ProjectFactory(shuttle=shuttle, project_id="ABCD")
    return live_server.url


def holder(position_column: int) -> str:
    slot = ShuttleSlot.objects.get(shuttle__name="G880", row=0, column=position_column)
    return slot.project.project_id if slot.project else ""


@pytest.mark.django_db(transaction=True)
class TestSetSlotScript:
    def test_sets_the_slot(self, platform, capsys):
        status = main(["--url", platform, "G880", "ABCD", "B1"])

        assert (status, holder(1)) == (0, "ABCD")
        assert "G880: ABCD" in capsys.readouterr().out

    def test_clear_frees_the_slot(self, platform):
        main(["--url", platform, "G880", "ABCD", "A1"])

        status = main(["--url", platform, "G880", "ABCD", "--clear"])

        assert (status, holder(0)) == (0, "")

    def test_a_refusal_shows_the_platforms_error(self, platform, capsys):
        status = main(["--url", platform, "G880", "NONE", "A1"])

        assert status == 1
        assert "G880 has no project 'NONE'" in capsys.readouterr().err

    def test_a_wrong_token_explains_the_404(self, platform, monkeypatch, capsys):
        monkeypatch.setenv("SLOT_API_TOKEN", "wrong")

        status = main(["--url", platform, "G880", "ABCD", "A1"])

        assert status == 1
        assert "wrong token" in capsys.readouterr().err

    def test_reads_the_token_from_a_file(self, platform, monkeypatch, tmp_path):
        monkeypatch.delenv("SLOT_API_TOKEN")
        token_file = tmp_path / "token"
        token_file.write_text(SCRIPT_BEARER + "\n")

        status = main(
            ["--url", platform, "--token-file", str(token_file), "G880", "ABCD", "A1"]
        )

        assert (status, holder(0)) == (0, "ABCD")

    def test_no_token_is_an_error(self, platform, monkeypatch, capsys):
        monkeypatch.delenv("SLOT_API_TOKEN")

        status = main(["--url", platform, "G880", "ABCD", "A1"])

        assert status == 1
        assert "No token" in capsys.readouterr().err


@pytest.mark.parametrize(
    "url", ["http://platform.wafer.space", "ftp://localhost", "platform.wafer.space"]
)
def test_refuses_to_send_the_token_in_clear(url):
    with pytest.raises(SetSlotError, match="not an https"):
        connect(url)


def test_needs_a_slot_or_clear():
    with pytest.raises(SystemExit):
        main(["G880", "ABCD"])


def test_imports_only_the_standard_library():
    source = (Path(__file__).parent.parent / "set_slot.py").read_text()
    imported = {
        line.split()[1].split(".")[0]
        for line in source.splitlines()
        if line.startswith(("import ", "from "))
    }

    assert imported <= set(sys.stdlib_module_names) | {"__future__"}
