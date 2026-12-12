"""Tests for services.slot_api: set the slot a project holds on a shuttle."""

from __future__ import annotations

from http import HTTPStatus

import pytest
from django.utils import timezone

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

    def test_a_blank_position_is_refused_not_a_clear(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        slot_at(shuttle, "A1").reserve(project, None)

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, str(project.pk), " ")

        assert excinfo.value.status == HTTPStatus.BAD_REQUEST
        assert held_by(shuttle, project) == ["A1"]

    def test_an_archived_project_is_a_conflict(self, shuttle):
        project = ProjectFactory(shuttle=shuttle, archived_at=timezone.now())

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, str(project.pk), "A1")

        assert excinfo.value.status == HTTPStatus.CONFLICT

    def test_a_test_only_shuttle_is_a_conflict(self):
        shuttle = ShuttleFactory(name="G873", is_test_only=True)
        ShuttleSlot.objects.create(shuttle=shuttle, slot_size=SlotSize.FULL)
        project = ProjectFactory(shuttle=shuttle)

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, str(project.pk), "A1")

        assert excinfo.value.status == HTTPStatus.CONFLICT


@pytest.mark.django_db
class TestClearingALeftBehindSlot:
    """Nothing else frees the slot of a project since cancelled or moved to
    another shuttle, so clearing finds any project holding a slot."""

    def test_clears_the_slot_of_a_cancelled_project(self, shuttle):
        project = ProjectFactory(shuttle=shuttle, project_id="GONE")
        slot_at(shuttle, "A1").reserve(project, None)
        Project.objects.filter(pk=project.pk).update(status=Project.Status.CANCELLED)

        result = set_project_slot(shuttle, "GONE", "")

        assert (result.released, held_by(shuttle, project)) == (["A1"], [])

    def test_clears_the_slot_of_a_project_moved_away(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        slot_at(shuttle, "A1").reserve(project, None)
        Project.objects.filter(pk=project.pk).update(
            shuttle=ShuttleFactory(name="G874")
        )

        result = set_project_slot(shuttle, str(project.pk), "")

        assert (result.released, held_by(shuttle, project)) == (["A1"], [])

    def test_a_code_shared_with_a_project_moved_away_is_ambiguous(self, shuttle):
        moved = ProjectFactory(shuttle=shuttle, project_id="ABCD")
        slot_at(shuttle, "A1").reserve(moved, None)
        Project.objects.filter(pk=moved.pk).update(shuttle=ShuttleFactory(name="G875"))
        ProjectFactory(shuttle=shuttle, project_id="ABCD")

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, "ABCD", "")

        assert excinfo.value.status == HTTPStatus.CONFLICT
        assert held_by(shuttle, moved) == ["A1"]

    def test_a_cancelled_project_is_still_not_placed(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        slot_at(shuttle, "A1").reserve(project, None)
        Project.objects.filter(pk=project.pk).update(status=Project.Status.CANCELLED)

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, str(project.pk), "B1")

        assert excinfo.value.status == HTTPStatus.NOT_FOUND


def occupy(slot: ShuttleSlot, project: Project) -> None:
    """Make ``slot`` occupied by ``project``: placed, past reservation."""
    ShuttleSlot.objects.filter(pk=slot.pk).update(
        project=project, status=ShuttleSlot.Status.OCCUPIED
    )


@pytest.mark.django_db
class TestAnOccupiedSlot:
    """A slot the project occupies is a placement: never released, and only
    staff move the project away from it."""

    def test_setting_the_occupied_slot_again_is_a_no_op(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        occupy(slot_at(shuttle, "A1"), project)

        result = set_project_slot(shuttle, str(project.pk), "A1")

        assert (result.slot, result.kept) == ("A1", ["A1"])

    def test_its_occupied_slot_again_still_releases_reserved_ones(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        occupy(slot_at(shuttle, "A1"), project)
        slot_at(shuttle, "B1").reserve(project, None)

        result = set_project_slot(shuttle, str(project.pk), "A1")

        assert (result.released, held_by(shuttle, project)) == (["B1"], [])

    def test_moving_an_occupying_project_is_refused(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        occupy(slot_at(shuttle, "A1"), project)

        with pytest.raises(SlotApiError) as excinfo:
            set_project_slot(shuttle, str(project.pk), "B1")

        assert excinfo.value.status == HTTPStatus.CONFLICT
        assert held_by(shuttle, project) == []

    def test_clearing_keeps_the_occupied_slot_and_says_so(self, shuttle):
        project = ProjectFactory(shuttle=shuttle)
        occupy(slot_at(shuttle, "A1"), project)
        slot_at(shuttle, "B1").reserve(project, None)

        result = set_project_slot(shuttle, str(project.pk), "")

        assert (result.released, result.kept) == (["B1"], ["A1"])
