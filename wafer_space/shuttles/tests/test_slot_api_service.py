"""Tests for services.slot_api: set the slot a project holds on a shuttle."""

from __future__ import annotations

from http import HTTPStatus

import pytest

from wafer_space.core.enums import SlotSize
from wafer_space.projects.models import Project
from wafer_space.projects.tests.factories import ProjectFactory
from wafer_space.shuttles.models import Shuttle
from wafer_space.shuttles.models import ShuttleSlot
from wafer_space.shuttles.services.slot_api import SlotApiError
from wafer_space.shuttles.services.slot_api import set_project_slot
from wafer_space.shuttles.tests.factories import ShuttleFactory

GRID_COLUMNS = 3  # A1 B1 C1 / A2 B2 C2


@pytest.fixture
def shuttle() -> Shuttle:
    """An open shuttle with a 2x3 grid of 1x1 slots."""
    shuttle = ShuttleFactory(name="G871")
    for index in range(2 * GRID_COLUMNS):
        row, column = divmod(index, GRID_COLUMNS)
        ShuttleSlot.objects.create(
            shuttle=shuttle, row=row, column=column, slot_size=SlotSize.FULL
        )
    return shuttle


def slot_at(shuttle: Shuttle, position: str) -> ShuttleSlot:
    return next(s for s in shuttle.slots.all() if s.grid_position == position)


def held_by(shuttle: Shuttle, project: Project) -> list[str]:
    return [
        s.grid_position
        for s in shuttle.slots.filter(
            project=project, status=ShuttleSlot.Status.RESERVED
        )
    ]


@pytest.mark.django_db
class TestSetProjectSlot:
    def test_places_the_project_by_its_code(self, shuttle):
        project = ProjectFactory(shuttle=shuttle, project_id="ABCD")

        result = set_project_slot(shuttle, "abcd", "b2")

        assert (result.slot, held_by(shuttle, project)) == ("B2", ["B2"])

    def test_places_the_project_by_its_uuid(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)

        set_project_slot(shuttle, str(project.pk), "A1")

        assert held_by(shuttle, project) == ["A1"]

    def test_moving_releases_the_old_slot(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        slot_at(shuttle, "A1").reserve(project, None)

        result = set_project_slot(shuttle, str(project.pk), "C2")

        assert (result.released, held_by(shuttle, project)) == (["A1"], ["C2"])

    def test_the_same_slot_again_changes_nothing(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        slot_at(shuttle, "A1").reserve(project, None)

        result = set_project_slot(shuttle, str(project.pk), "A1")

        assert (result.released, held_by(shuttle, project)) == ([], ["A1"])

    def test_an_empty_position_releases_every_slot(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        slot_at(shuttle, "A1").reserve(project, None)
        slot_at(shuttle, "B1").reserve(project, None)

        result = set_project_slot(shuttle, str(project.pk), "")

        assert (result.released, held_by(shuttle, project)) == (["A1", "B1"], [])

    def test_a_slot_of_another_project_is_refused(self, shuttle):
        other = ProjectFactory(shuttle=shuttle)
        slot_at(shuttle, "A1").reserve(other, None)
        project = ProjectFactory(shuttle=shuttle)

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, str(project.pk), "A1")

        assert excinfo.value.status == HTTPStatus.CONFLICT
        assert held_by(shuttle, other) == ["A1"]

    def test_replace_takes_a_slot_of_another_project(self, shuttle):
        other = ProjectFactory(shuttle=shuttle, project_id="OTHR")
        slot_at(shuttle, "A1").reserve(other, None)
        project = ProjectFactory(shuttle=shuttle)

        result = set_project_slot(shuttle, str(project.pk), "A1", replace=True)

        assert (result.replaced, held_by(shuttle, project)) == ("OTHR", ["A1"])

    def test_a_refusal_keeps_the_old_slot(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        slot_at(shuttle, "A1").reserve(project, None)
        ShuttleSlot.objects.filter(pk=slot_at(shuttle, "B1").pk).update(
            status=ShuttleSlot.Status.OCCUPIED
        )

        with pytest.raises(SlotApiError):
            set_project_slot(shuttle, str(project.pk), "B1")

        assert held_by(shuttle, project) == ["A1"]

    def test_size_mismatch_is_a_warning(self, shuttle):
        project = ProjectFactory(shuttle=shuttle, slot_size=SlotSize.HALF_WIDTH)

        result = set_project_slot(shuttle, str(project.pk), "A1")

        assert "Size mismatch" in result.warning

    def test_an_unknown_slot_is_not_found(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, str(project.pk), "Z9")

        assert excinfo.value.status == HTTPStatus.NOT_FOUND

    def test_a_project_of_another_shuttle_is_not_found(self, shuttle):
        project = ProjectFactory(shuttle=ShuttleFactory(name="G872"))

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, str(project.pk), "A1")

        assert excinfo.value.status == HTTPStatus.NOT_FOUND

    def test_a_cancelled_project_is_not_found(self, shuttle):
        project = ProjectFactory(shuttle=shuttle, status=Project.Status.CANCELLED)

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, str(project.pk), "A1")

        assert excinfo.value.status == HTTPStatus.NOT_FOUND

    def test_the_reservation_has_no_user(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)

        set_project_slot(shuttle, str(project.pk), "A1")

        assert slot_at(shuttle, "A1").reserved_by is None
