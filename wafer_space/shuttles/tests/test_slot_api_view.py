"""Tests for the slot API endpoint (POST /shuttles/<name>/set-slot.json)."""

from __future__ import annotations

import hashlib
import json
from http import HTTPStatus

import pytest
from django.test import Client
from django.urls import reverse

from wafer_space.core.enums import SlotSize
from wafer_space.projects.tests.factories import ProjectFactory
from wafer_space.shuttles.models import Shuttle
from wafer_space.shuttles.models import ShuttleSlot
from wafer_space.shuttles.tests.factories import ShuttleFactory

SLOT_BEARER = "test-slot-api-bearer"
BEARER_SHA256 = hashlib.sha256(SLOT_BEARER.encode()).hexdigest()
RUN_SHEET_BEARER = "test-run-sheet-bearer"


@pytest.fixture
def token_set(settings):
    settings.SLOT_API_TOKEN_SHA256 = BEARER_SHA256
    settings.RUN_SHEET_TOKEN_SHA256 = hashlib.sha256(
        RUN_SHEET_BEARER.encode()
    ).hexdigest()


@pytest.fixture
def shuttle() -> Shuttle:
    shuttle = ShuttleFactory(name="G870")
    ShuttleSlot.objects.create(shuttle=shuttle, row=0, column=0, slot_size="1x1")
    ShuttleSlot.objects.create(shuttle=shuttle, row=0, column=1, slot_size="1x1")
    return shuttle


def post(
    client: Client,
    name: str,
    body: object,
    auth: str | None = f"Bearer {SLOT_BEARER}",
):
    url = reverse("shuttles:set_slot", kwargs={"name": name})
    headers = {"Authorization": auth} if auth is not None else {}
    content = body if isinstance(body, bytes) else json.dumps(body).encode()
    return client.post(
        url, data=content, content_type="application/json", headers=headers
    )


@pytest.mark.django_db
@pytest.mark.usefixtures("token_set")
class TestSetSlotAccess:
    """Only the slot API token may use the endpoint; anything else is a 404."""

    def test_token_sets_the_slot(self, shuttle):
        project = ProjectFactory(shuttle=shuttle, project_id="ABCD")

        response = post(Client(), "G870", {"project": "ABCD", "slot": "B1"})

        assert response.status_code == HTTPStatus.OK
        assert shuttle.slots.get(row=0, column=1).project == project

    def test_needs_no_csrf_token(self, shuttle):
        ProjectFactory(shuttle=shuttle, project_id="ABCD")
        client = Client(enforce_csrf_checks=True)

        response = post(client, "G870", {"project": "ABCD", "slot": "A1"})

        assert response.status_code == HTTPStatus.OK

    @pytest.mark.parametrize(
        "auth",
        [
            None,
            "",
            "Bearer",
            "Bearer wrong",
            f"Basic {SLOT_BEARER}",
            f"Bearer {RUN_SHEET_BEARER}",  # the read-only token cannot write
        ],
    )
    def test_anything_but_the_token_is_not_found(self, shuttle, auth):
        project = ProjectFactory(shuttle=shuttle, project_id="ABCD")

        response = post(Client(), "G870", {"project": "ABCD", "slot": "A1"}, auth)

        assert response.status_code == HTTPStatus.NOT_FOUND
        assert not shuttle.slots.filter(project=project).exists()

    def test_a_nul_in_the_shuttle_name_is_not_found(self):
        # Django decodes %00 into the name; PostgreSQL would refuse it (500).
        response = post(Client(), "G8\x0070", {"project": "ABCD", "slot": "A1"})

        assert response.status_code == HTTPStatus.NOT_FOUND

    def test_unknown_shuttle_is_not_found(self):
        response = post(Client(), "G899", {"project": "ABCD", "slot": "A1"})

        assert response.status_code == HTTPStatus.NOT_FOUND

    def test_get_is_not_allowed(self, client, shuttle):
        url = reverse("shuttles:set_slot", kwargs={"name": shuttle.name})

        response = client.get(url, headers={"Authorization": f"Bearer {SLOT_BEARER}"})

        assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED


@pytest.mark.django_db
def test_endpoint_is_disabled_without_the_setting(settings, shuttle):
    settings.SLOT_API_TOKEN_SHA256 = None
    ProjectFactory(shuttle=shuttle, project_id="ABCD")

    response = post(Client(), "G870", {"project": "ABCD", "slot": "A1"})

    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.django_db
@pytest.mark.usefixtures("token_set")
class TestSetSlotRequests:
    """Bad bodies are 400s; refusals carry the service's status and error."""

    @pytest.mark.parametrize(
        "body",
        [
            b"not json",
            b"\xff",
            ["ABCD", "A1"],
            {"slot": "A1"},
            {"project": "", "slot": "A1"},
            {"project": "ABCD"},  # a missing slot must not clear the slot
            {"project": "ABCD", "slot": None},
            {"project": "ABCD", "slot": " "},  # blank is not "" (clear)
            {"project": "AB\x00CD", "slot": "A1"},  # NUL: PostgreSQL refuses it
            b'{"project": "\\ud800AB", "slot": "A1"}',  # a lone surrogate
            {"project": "ABCD", "slot": "\u017f1"},  # U+017F upper()s to "S1"
            b'{"project": ' + b"1" * 5000 + b"}",  # over the 4300-digit limit
            b"[" * 100_000,  # nesting too deep: RecursionError
            {"project": "ABCD", "slot": "A1", "replace": "yes"},
        ],
    )
    def test_a_bad_body_is_a_bad_request(self, shuttle, body):
        ProjectFactory(shuttle=shuttle, project_id="ABCD")

        response = post(Client(), "G870", body)

        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert response.json()["success"] is False

    def test_success_reports_the_change(self, shuttle):
        project = ProjectFactory(
            shuttle=shuttle, project_id="ABCD", slot_size=SlotSize.HALF_WIDTH
        )

        response = post(Client(), "G870", {"project": "abcd", "slot": "a1"})

        assert response.json() == {
            "success": True,
            "shuttle": "G870",
            "project": {
                "uuid": str(project.pk),
                "project_id": "ABCD",
                "name": project.name,
            },
            "slot": "A1",
            "released": [],
            "replaced": "",
            "warning": "Size mismatch: Project is 0p5x1 but slot is 1x1",
            "kept": [],
        }

    def test_replace_takes_a_slot_of_another_project(self, shuttle):
        other = ProjectFactory(shuttle=shuttle, project_id="OTHR")
        shuttle.slots.get(row=0, column=0).reserve(other, None)
        ProjectFactory(shuttle=shuttle, project_id="ABCD")

        response = post(
            Client(), "G870", {"project": "ABCD", "slot": "A1", "replace": True}
        )

        assert response.json()["replaced"] == "OTHR"

    def test_a_taken_slot_is_a_conflict(self, shuttle):
        other = ProjectFactory(shuttle=shuttle)
        shuttle.slots.get(row=0, column=0).reserve(other, None)
        ProjectFactory(shuttle=shuttle, project_id="ABCD")

        response = post(Client(), "G870", {"project": "ABCD", "slot": "A1"})

        assert response.status_code == HTTPStatus.CONFLICT
        assert "replace" in response.json()["error"]

    def test_an_unknown_project_is_not_found_with_an_error(self, shuttle):
        response = post(Client(), "G870", {"project": "NONE", "slot": "A1"})

        assert response.status_code == HTTPStatus.NOT_FOUND
        assert response.json() == {
            "success": False,
            "error": "G870 has no project 'NONE'",
        }
