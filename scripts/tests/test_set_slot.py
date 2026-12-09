"""Tests for scripts/set_slot.py, run against a live server of the platform."""

from __future__ import annotations

import hashlib
import io
import json
import socketserver
import sys
import threading
from pathlib import Path

import pytest

from scripts.set_slot import EXIT_UNKNOWN_OUTCOME
from scripts.set_slot import SetSlotError
from scripts.set_slot import connect
from scripts.set_slot import describe
from scripts.set_slot import main
from wafer_space.projects.tests.factories import ProjectFactory
from wafer_space.shuttles.models import Shuttle
from wafer_space.shuttles.models import ShuttleSlot
from wafer_space.shuttles.tests.factories import ShuttleFactory

SCRIPT_BEARER = "test-set-slot-script-bearer"
# Port 9 (discard) on this machine: a test that must fail before connecting
# can never reach the real platform, even if the order in main() changes.
OFFLINE = "http://127.0.0.1:9"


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

    def test_replace_takes_a_slot_of_another_project(self, platform, capsys):
        ProjectFactory(shuttle=Shuttle.objects.get(name="G880"), project_id="OTHR")
        main(["--url", platform, "G880", "OTHR", "A1"])

        status = main(["--url", platform, "G880", "ABCD", "A1", "--replace"])

        assert (status, holder(0)) == (0, "ABCD")
        assert "replaced project: OTHR" in capsys.readouterr().out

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
    "url", ["https://a..b", "https://.example", f"https://{'a' * 64}.example"]
)
def test_a_host_name_idna_rejects_is_an_error_not_a_traceback(url, monkeypatch, capsys):
    # IDNA encoding fails before any network I/O, so this stays offline.
    monkeypatch.setenv("SLOT_API_TOKEN", SCRIPT_BEARER)

    status = main(["--url", url, "G880", "ABCD", "A1"])

    assert status == 1
    assert "failed" in capsys.readouterr().err


@pytest.mark.parametrize(
    "url", ["http://platform.wafer.space", "ftp://localhost", "platform.wafer.space"]
)
def test_refuses_to_send_the_token_in_clear(url):
    with pytest.raises(SetSlotError, match="not an https"):
        connect(url)


def test_needs_a_slot_or_clear():
    with pytest.raises(SystemExit):
        main(["G880", "ABCD"])


@pytest.mark.parametrize(
    ("url", "host", "port"),
    [("http://[::1]", "::1", 80), ("https://[2001:db8::1]", "2001:db8::1", 443)],
)
def test_an_ipv6_host_without_a_port_gets_the_default_port(url, host, port):
    connection, _prefix = connect(url)

    assert (connection.host, connection.port) == (host, port)


@pytest.mark.parametrize(
    ("url", "error"),
    [
        ("https:///", "has no host name"),
        ("https://[::1", "not a valid URL"),
        ("https://[abc]/", "not a valid URL"),
        ("https://platform.wafer.space/ü", "non-ASCII path"),
    ],
)
def test_a_malformed_url_is_an_error_not_a_traceback(url, error):
    with pytest.raises(SetSlotError, match=error):
        connect(url)


URL_USERINFO = "not-a-real-credential"


def test_a_url_with_credentials_is_refused_without_echoing_them():
    with pytest.raises(SetSlotError) as excinfo:
        connect(f"https://user:{URL_USERINFO}@platform.wafer.space")

    assert URL_USERINFO not in str(excinfo.value)


def test_describe_a_kept_slot_is_not_no_slot():
    result = {
        "shuttle": "G880",
        "project": {"uuid": "u", "project_id": "ABCD", "name": "Chip"},
        "slot": "",
        "released": [],
        "replaced": "",
        "warning": "",
        "kept": ["A1"],
    }

    assert "is now in no reserved slot" in describe(result)


def test_describe_replaces_control_characters():
    result = {
        "shuttle": "G880",
        "project": {"uuid": "u", "project_id": "ABCD", "name": "\x1b[2KChip"},
        "slot": "A1",
        "released": [],
        "replaced": "",
        "warning": "",
    }

    assert "\x1b" not in describe(result)


def test_describe_shows_kept_occupied_slots():
    result = {
        "shuttle": "G880",
        "project": {"uuid": "u", "project_id": "ABCD", "name": "Chip"},
        "slot": "",
        "released": ["B1"],
        "replaced": "",
        "warning": "",
        "kept": ["A1"],
    }

    assert "kept (occupied, only staff move it): A1" in describe(result)


def test_imports_only_the_standard_library():
    source = (Path(__file__).parent.parent / "set_slot.py").read_text()
    imported = {
        line.split()[1].split(".")[0]
        for line in source.splitlines()
        if line.startswith(("import ", "from "))
    }

    assert imported <= set(sys.stdlib_module_names) | {"__future__"}


@pytest.mark.parametrize(
    "argv",
    [
        ["G880", "ABCD", " "],  # a blank SLOT, e.g. an empty padded cell
        ["G880", "ABCD", "--clear", "--replace"],
        ["G8\udcff", "ABCD", "A1"],  # an undecodable argv byte (surrogateescape)
        ["G880", "AB\x1bCD", "A1"],  # a control character
    ],
)
def test_rejects_meaningless_arguments(argv):
    with pytest.raises(SystemExit):
        main(argv)


def test_a_url_with_a_query_is_refused():
    with pytest.raises(SetSlotError, match="query or fragment"):
        connect("https://platform.wafer.space/?x=1")


def test_a_bad_port_is_an_error_not_a_traceback():
    with pytest.raises(SetSlotError, match="not a valid URL"):
        connect("https://platform.wafer.space:abc")


def test_a_binary_token_file_is_an_error(tmp_path, capsys):
    token_file = tmp_path / "token"
    token_file.write_bytes(b"\xff\xfe")

    status = main(
        ["--url", OFFLINE, "--token-file", str(token_file), "G880", "ABCD", "A1"]
    )

    assert status == 1
    assert "not a text file" in capsys.readouterr().err


def test_a_non_ascii_token_is_an_error_that_hides_it(monkeypatch, capsys):
    monkeypatch.setenv("SLOT_API_TOKEN", "tökén")

    status = main(["--url", OFFLINE, "G880", "ABCD", "A1"])

    assert status == 1
    assert "tökén" not in capsys.readouterr().err


class FakePlatform(socketserver.StreamRequestHandler):
    """Reads one HTTP request and answers 200 with ``answer``, claiming
    ``length`` bytes (more than are sent makes the client's read incomplete)."""

    answer: bytes = b""
    length: int = 0

    def handle(self) -> None:
        content_length = 0
        while (line := self.rfile.readline()) not in {b"\r\n", b""}:
            name, _, value = line.decode("latin-1").partition(":")
            if name.lower() == "content-length":
                content_length = int(value)
        self.rfile.read(content_length)
        head = (
            "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
            f"Content-Length: {self.length}\r\nConnection: close\r\n\r\n"
        )
        self.wfile.write(head.encode() + self.answer)


@pytest.fixture
def fake_platform(request):
    """The URL of a server answering POSTs with ``request.param``, a
    (body, Content-Length) pair."""
    answer, length = request.param
    handler = type("Handler", (FakePlatform,), {"answer": answer, "length": length})
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


# Every key of a set-slot answer, but "project" is a string, not an object:
# describe() used to raise TypeError on it.
FLAT_PROJECT = (
    b'{"success": true, "shuttle": "G880", "project": "ABCD", "slot": "A1", '
    b'"released": [], "replaced": "", "warning": ""}'
)
# Bodies json.loads refuses with other than JSONDecodeError: an integer over
# the 4300-digit limit (ValueError) and nesting too deep (RecursionError).
HUGE_NUMBER = b'{"a": ' + b"1" * 5000 + b"}"
DEEP_NESTING = b"[" * 100_000 + b"]" * 100_000


@pytest.mark.parametrize(
    ("fake_platform", "error"),
    [
        ((b'{"success": true}', 17), "not a set-slot answer"),
        ((FLAT_PROJECT, len(FLAT_PROJECT)), "not a set-slot answer"),
        ((HUGE_NUMBER, len(HUGE_NUMBER)), "not JSON"),
        ((DEEP_NESTING, len(DEEP_NESTING)), "not JSON"),
    ],
    indirect=["fake_platform"],
)
def test_a_wrong_answer_is_an_error_not_a_traceback(
    fake_platform, error, monkeypatch, capsys
):
    monkeypatch.setenv("SLOT_API_TOKEN", SCRIPT_BEARER)

    status = main(["--url", fake_platform, "G880", "ABCD", "A1"])

    assert status == 1
    assert error in capsys.readouterr().err


# A valid set-slot answer for a project whose name cp1252 cannot encode.
CJK_NAME_ANSWER = json.dumps(
    {
        "success": True,
        "shuttle": "G880",
        "project": {"uuid": "u", "project_id": "ABCD", "name": "\u82af\u7247 chip"},
        "slot": "A1",
        "released": [],
        "replaced": "",
        "warning": "",
        "kept": [],
    }
).encode()


@pytest.mark.parametrize(
    "fake_platform", [(CJK_NAME_ANSWER, len(CJK_NAME_ANSWER))], indirect=True
)
def test_a_name_the_terminal_cannot_encode_still_reports_success(
    fake_platform, monkeypatch
):
    monkeypatch.setenv("SLOT_API_TOKEN", SCRIPT_BEARER)
    stdout = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", stdout)

    status = main(["--url", fake_platform, "G880", "ABCD", "A1"])

    stdout.flush()
    assert status == 0
    assert b"\\u82af" in stdout.buffer.getvalue()


@pytest.mark.parametrize(
    "fake_platform",
    [(b'{"succ', 100)],  # the body ends early: IncompleteRead
    indirect=True,
)
def test_no_full_answer_is_an_unknown_outcome_not_a_failure(
    fake_platform, monkeypatch, capsys
):
    # The request reached the platform, which may have made the change.
    monkeypatch.setenv("SLOT_API_TOKEN", SCRIPT_BEARER)

    status = main(["--url", fake_platform, "G880", "ABCD", "A1"])

    assert status == EXIT_UNKNOWN_OUTCOME
    assert "may or may not have been made" in capsys.readouterr().err


def test_an_unsent_request_is_a_failure(monkeypatch, capsys):
    # Nothing listens on OFFLINE: the request never left, nothing changed.
    monkeypatch.setenv("SLOT_API_TOKEN", SCRIPT_BEARER)

    status = main(["--url", OFFLINE, "G880", "ABCD", "A1"])

    assert status == 1
    assert "failed" in capsys.readouterr().err
