#!/usr/bin/env python3
"""Set the shuttle slot of a project on platform.wafer.space.

Needs only the Python standard library, so it can be copied anywhere::

    export SLOT_API_TOKEN=...            # or --token-file PATH
    python3 set_slot.py G803 ABCD B3     # put project ABCD in slot B3
    python3 set_slot.py G803 ABCD --clear
    python3 set_slot.py G803 ABCD B3 --replace   # B3 holds another project

PROJECT is the project's 4-character code or its UUID. SET means ONLY this
slot: any other slot the project had reserved on that shuttle is freed (and
listed as "released"), even if staff gave it several on purpose. Occupied
slots are never touched. The token is never taken on the command line,
where other users could read it in the process list.

The platform answers 404 to a wrong token, so a 404 without a JSON error
means a wrong token, the endpoint switched off, or an unknown shuttle.

Exit status: 0 set, 1 refused or failed (nothing changed), 2 bad usage,
3 no answer after the request was sent: the change may or may not have been
made, so run the same command again to see (setting a slot is idempotent).
"""

from __future__ import annotations

import argparse
import http.client
import io
import json
import os
import sys
import urllib.parse
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

DEFAULT_URL = "https://platform.wafer.space"
BEARER_ENV = "SLOT_API_TOKEN"
TIMEOUT_S = 30
# The exit status when the request was sent but no full answer came back.
EXIT_UNKNOWN_OUTCOME = 3
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# The string fields describe() reads from a successful answer and its project.
ANSWER_TEXT = ("shuttle", "slot", "replaced", "warning")
PROJECT_TEXT = ("uuid", "project_id", "name")


class SetSlotError(Exception):
    """The platform refused the request, or it could not be made."""


class UnknownOutcomeError(SetSlotError):
    """The request was sent but no full answer came back: the platform may
    have made the change."""


@dataclass(frozen=True)
class SlotChange:
    """The change to ask for: put ``project`` in ``slot`` ("" for none)."""

    shuttle: str
    project: str
    slot: str
    replace: bool = False


def connect(base_url: str) -> tuple[http.client.HTTPConnection, str]:
    """A connection to ``base_url`` and its path prefix. HTTPS only, except
    to this machine, so the token never crosses the network in clear."""
    try:
        parts = urllib.parse.urlsplit(base_url)
        port = parts.port
    except ValueError as exc:  # e.g. https://[::1 or https://host:abc
        msg = f"{base_url} is not a valid URL: {exc}"
        raise SetSlotError(msg) from exc
    if parts.query or parts.fragment:
        msg = f"{base_url} has a query or fragment: give the site's base URL"
        raise SetSlotError(msg)
    if parts.username or parts.password:
        # Never echo the URL: it holds credentials this script would drop.
        msg = "--url has a user name or password: give the site's base URL"
        raise SetSlotError(msg)
    if parts.scheme in {"http", "https"} and not parts.hostname:
        msg = f"{base_url} has no host name"
        raise SetSlotError(msg)
    if not parts.path.isascii():
        # http.client sends the request line as ASCII and would raise.
        msg = f"{base_url} has a non-ASCII path: percent-encode it"
        raise SetSlotError(msg)
    # The port is always passed: given none, http.client would read the last
    # ":" group of an IPv6 host (urlsplit drops its brackets) as the port.
    if parts.scheme == "https" and parts.hostname:
        connection: http.client.HTTPConnection = http.client.HTTPSConnection(
            parts.hostname, port or http.client.HTTPS_PORT, timeout=TIMEOUT_S
        )
    elif parts.scheme == "http" and parts.hostname in LOCAL_HOSTS:
        connection = http.client.HTTPConnection(
            parts.hostname, port or http.client.HTTP_PORT, timeout=TIMEOUT_S
        )
    else:
        msg = f"{base_url} is not an https:// URL: refusing to send the token"
        raise SetSlotError(msg)
    return connection, parts.path.rstrip("/")


def set_slot(base_url: str, token: str, change: SlotChange) -> dict[str, Any]:
    """POST ``change`` and return the platform's JSON answer. http.client
    never follows redirects, so the token goes to ``base_url``'s host only."""
    connection, prefix = connect(base_url)
    name = urllib.parse.quote(change.shuttle, safe="")
    body = json.dumps(
        {"project": change.project, "slot": change.slot, "replace": change.replace}
    )
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    # OSError: timeouts, refused connections, TLS errors; HTTPException: a
    # broken answer (IncompleteRead, BadStatusLine), e.g. from a proxy;
    # ValueError: input http.client or socket cannot encode, such as a host
    # name IDNA rejects (https://a..b raises UnicodeError).
    errors = (OSError, http.client.HTTPException, ValueError)
    try:
        try:
            connection.request(
                "POST", f"{prefix}/shuttles/{name}/set-slot.json", body, headers
            )
        except errors as exc:
            msg = f"Request to {base_url} failed: {exc}"
            raise SetSlotError(msg) from exc
        try:
            response = connection.getresponse()
            data = response.read()
        except errors as exc:
            # Sent, so the platform may have committed it: never say "failed".
            msg = (
                f"No answer from {base_url} ({exc}): the change may or may not "
                "have been made; run the same command again to see"
            )
            raise UnknownOutcomeError(msg) from exc
    finally:
        connection.close()
    try:
        answer = json.loads(data)
    # ValueError covers JSONDecodeError, UnicodeDecodeError and an integer
    # over the 4300-digit limit; RecursionError, very deep nesting.
    except (ValueError, RecursionError):
        answer = None
    if response.status != HTTPStatus.OK or not isinstance(answer, dict):
        raise SetSlotError(error_message(response.status, answer))
    if not is_set_slot_answer(answer):
        msg = "HTTP 200 but not a set-slot answer: is --url right?"
        raise SetSlotError(msg)
    return answer


def is_set_slot_answer(answer: dict[str, Any]) -> bool:
    """Whether ``answer`` is a set-slot success with every field describe()
    reads, of the right type (not, say, a proxy's or another version's)."""
    project = answer.get("project")
    released = answer.get("released")
    kept = answer.get("kept", [])
    return (
        answer.get("success") is True
        and all(isinstance(answer.get(key), str) for key in ANSWER_TEXT)
        and isinstance(project, dict)
        and all(isinstance(project.get(key), str) for key in PROJECT_TEXT)
        and isinstance(released, list)
        and all(isinstance(position, str) for position in released)
        and isinstance(kept, list)
        and all(isinstance(position, str) for position in kept)
    )


def error_message(status: int, answer: object) -> str:
    """The platform's JSON error, else a hint from the status."""
    error = answer.get("error") if isinstance(answer, dict) else None
    if error:
        return f"HTTP {status}: {error}"
    if status == HTTPStatus.NOT_FOUND:
        return (
            "HTTP 404: wrong token, slot API switched off on the platform, "
            "or no such shuttle"
        )
    if HTTPStatus.MULTIPLE_CHOICES <= status < HTTPStatus.BAD_REQUEST:
        return f"HTTP {status}: redirected, not followed: is --url right?"
    if status == HTTPStatus.OK:
        return "HTTP 200 but the answer is not JSON: is --url right?"
    return f"HTTP {status}: the platform refused the request"


def read_token(token_file: str | None) -> str:
    """The token from ``token_file``, else from $SLOT_API_TOKEN."""
    source = token_file or f"${BEARER_ENV}"
    if token_file:
        try:
            token = Path(token_file).read_text(encoding="utf-8").strip()
        except UnicodeDecodeError as exc:
            msg = f"{source} is not a text file"
            raise SetSlotError(msg) from exc
    else:
        token = os.environ.get(BEARER_ENV, "").strip()
    if not token:
        msg = f"No token: {source} is empty or unset"
        raise SetSlotError(msg)
    if not (token.isascii() and token.isprintable()) or " " in token:
        # Never echo it: the message must not leak a mistyped token.
        msg = f"The token in {source} has characters a token cannot contain"
        raise SetSlotError(msg)
    return token


def describe(result: dict[str, Any]) -> str:
    """One line per fact the platform reported."""
    project = result["project"]
    label = project["project_id"] or project["uuid"]
    if result["slot"]:
        where = f"slot {result['slot']}"
    elif result.get("kept"):
        where = "no reserved slot"  # it is still placed in the kept slots
    else:
        where = "no slot"
    lines = [f"{result['shuttle']}: {label} ({project['name']}) is now in {where}"]
    if result["released"]:
        lines.append(f"released: {', '.join(result['released'])}")
    if result.get("kept"):
        kept = ", ".join(result["kept"])
        lines.append(f"kept (occupied, only staff move it): {kept}")
    if result["replaced"]:
        lines.append(f"replaced project: {result['replaced']}")
    if result["warning"]:
        lines.append(f"warning: {result['warning']}")
    return "\n".join(printable(line) for line in lines) + "\n"


def printable(text: str) -> str:
    """``text`` with control characters (terminal escape sequences, say, in
    a customer-chosen project name) replaced by "?" before it is printed."""
    return "".join(char if char.isprintable() else "?" for char in text)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Set the shuttle slot of a project on platform.wafer.space. The "
            "project ends up with only this slot: any other slot it had "
            "reserved on the shuttle is freed."
        ),
        epilog=f"The token is read from --token-file or ${BEARER_ENV}.",
    )
    parser.add_argument("shuttle", help="Shuttle name, e.g. G803")
    parser.add_argument("project", help="Project code (e.g. ABCD) or UUID")
    parser.add_argument("slot", nargs="?", default="", help="Slot, e.g. B3")
    parser.add_argument(
        "--clear", action="store_true", help="Free the project's slot instead"
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Take the slot even if another project holds it",
    )
    parser.add_argument(
        "--token-file", help=f"File holding the token (else ${BEARER_ENV})"
    )
    parser.add_argument("--url", default=DEFAULT_URL, help=f"Default: {DEFAULT_URL}")
    args = parser.parse_args(argv)
    args.slot = args.slot.strip()  # a blank (e.g. " ") SLOT is no SLOT
    for value in (args.shuttle, args.project, args.slot):
        # Names, codes, UUIDs and positions are all printable ASCII; this
        # also stops undecodable argv bytes (surrogates) from crashing quote().
        if not (value.isascii() and value.isprintable()):
            parser.error(f"{printable(value)!r} is not a shuttle, project or slot")
    if bool(args.slot) == args.clear:
        parser.error("give a SLOT or --clear, not both or neither")
    if args.clear and args.replace:
        parser.error("--replace only applies to a SLOT, not to --clear")
    return args


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns the exit status."""
    for stream in (sys.stdout, sys.stderr):
        # A project name may hold characters the terminal's encoding lacks
        # (e.g. cp1252): print them escaped rather than crash after the
        # platform has made the change, which would read as exit 1, failed.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    args = parse_args(argv)
    try:
        change = SlotChange(args.shuttle, args.project, args.slot, args.replace)
        result = set_slot(args.url, read_token(args.token_file), change)
    except (SetSlotError, OSError) as exc:
        sys.stderr.write(f"set_slot: {printable(str(exc))}\n")
        return EXIT_UNKNOWN_OUTCOME if isinstance(exc, UnknownOutcomeError) else 1
    sys.stdout.write(describe(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
