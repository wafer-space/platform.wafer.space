"""Set the slot a project holds on a shuttle: the slot API.

scripts/set_slot.py drives this through POST /shuttles/<name>/set-slot.json
(views.SetSlotView). "Set" means that afterwards the project has exactly the
named slot reserved on that shuttle (or none, for an empty position): any
other slot it had reserved there is released, even if staff reserved
several on purpose. Occupied slots (a placement already made) are never
released: reserve() refuses them too.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

from django.db import transaction
from django.db.models import Q

from wafer_space.projects.models import Project
from wafer_space.shuttles.models import Shuttle
from wafer_space.shuttles.models import ShuttleSlot

logger = logging.getLogger(__name__)


class SlotApiError(Exception):
    """A request the slot API refuses; ``status`` is its HTTP status."""

    def __init__(self, message: str, status: HTTPStatus) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class SetSlotResult:
    """What set_project_slot changed."""

    shuttle: Shuttle
    project: Project
    slot: str  # the slot the project now holds, "" for none
    released: list[str]  # other slots of the project's that were freed
    replaced: str  # the project displaced from ``slot``, "" for none
    warning: str  # reserve()'s warnings (size mismatch, deadline), or ""
    kept: list[str]  # slots the project occupies (placed), never released

    def as_dict(self) -> dict[str, Any]:
        """The JSON the endpoint answers with."""
        return {
            "success": True,
            "shuttle": self.shuttle.name,
            "project": {
                "uuid": str(self.project.pk),
                "project_id": self.project.project_id,
                "name": self.project.name,
            },
            "slot": self.slot,
            "released": self.released,
            "replaced": self.replaced,
            "warning": self.warning,
            "kept": self.kept,
        }


def project_label(project: Project) -> str:
    """The project's 4-character code, else its UUID."""
    return project.project_id or str(project.pk)


def find_project(shuttle: Shuttle, ref: str, *, clearing: bool = False) -> Project:
    """The non-cancelled project on ``shuttle`` that ``ref`` names: its UUID,
    or its project code (unique per shuttle, any case). When ``clearing``,
    also any project holding a slot of ``shuttle``, so a slot left behind
    by a project since cancelled or moved to another shuttle can be freed:
    nothing else releases those."""
    wanted = Q(shuttle=shuttle) & ~Q(status=Project.Status.CANCELLED)
    if clearing:
        wanted |= Q(
            shuttle_slots__shuttle=shuttle,
            shuttle_slots__status=ShuttleSlot.Status.RESERVED,
        )
    projects = Project.objects.filter(wanted).distinct()
    ref = ref.strip()
    try:
        projects = projects.filter(pk=uuid.UUID(ref))
    except ValueError:
        projects = projects.filter(project_id__iexact=ref)
    found = list(projects[:2])
    if not found:
        msg = f"{shuttle.name} has no project {ref!r}"
        raise SlotApiError(msg, HTTPStatus.NOT_FOUND)
    if len(found) > 1:
        msg = f"More than one project on {shuttle.name} is {ref!r}: use its UUID"
        raise SlotApiError(msg, HTTPStatus.CONFLICT)
    return found[0]


def set_project_slot(
    shuttle: Shuttle, project_ref: str, position: str, *, replace: bool = False
) -> SetSlotResult:
    """Put the project ``project_ref`` names in the slot at ``position``
    (e.g. "B3") of ``shuttle``, releasing any other slot it has reserved
    there; an empty ``position`` releases them all. A slot held by another
    project is taken only with ``replace``. Raises SlotApiError, changing
    nothing.

    A slot the project *occupies* (a placement already made) is never
    released and is reported as ``kept``. Setting the project to that slot
    leaves it as it is (other slots it had reserved are still released);
    setting it to another is refused: only staff move a placed project.

    Only an exactly empty ``position`` clears: a blank one such as " " (a
    padded empty spreadsheet cell) is refused, not taken as "none"."""
    if position and not position.strip():
        msg = 'A blank slot is not a position: send "" to free the slot'
        raise SlotApiError(msg, HTTPStatus.BAD_REQUEST)
    position = position.strip().upper()
    with transaction.atomic():
        # Lock the shuttle's slots so concurrent calls cannot interleave.
        slots = list(ShuttleSlot.objects.select_for_update().filter(shuttle=shuttle))
        project = find_project(shuttle, project_ref, clearing=not position)
        occupied = [
            slot
            for slot in slots
            if slot.project_id == project.pk
            and slot.status == ShuttleSlot.Status.OCCUPIED
        ]
        target = None
        replaced = warning = ""
        if position:
            target = next((s for s in slots if s.grid_position == position), None)
            if target is None:
                msg = f"{shuttle.name} has no slot {position}"
                raise SlotApiError(msg, HTTPStatus.NOT_FOUND)
            if occupied and target not in occupied:
                msg = (
                    f"Project {project_label(project)} occupies "
                    f"{', '.join(s.grid_position for s in occupied)} (already "
                    "placed): only staff can move it"
                )
                raise SlotApiError(msg, HTTPStatus.CONFLICT)
            if target not in occupied:
                replaced, warning = reserve_target(project, target, replace=replace)
        released = []
        for slot in slots:
            held = (
                slot.project_id == project.pk
                and slot.status == ShuttleSlot.Status.RESERVED
            )
            if held and slot != target:
                slot.cancel_reservation()
                released.append(slot.grid_position)
    logger.info(
        "Slot API: %s project %s -> %r (released %s, replaced %r)",
        shuttle.name,
        project_label(project),
        position,
        released,
        replaced,
    )
    return SetSlotResult(
        shuttle=shuttle,
        project=project,
        slot=position,
        released=released,
        replaced=replaced,
        warning=warning,
        kept=[slot.grid_position for slot in occupied],
    )


def reserve_target(
    project: Project, target: ShuttleSlot, *, replace: bool
) -> tuple[str, str]:
    """Reserve ``target`` for ``project``, taking it from another project
    only with ``replace``. Returns the displaced project ("" for none) and
    reserve()'s warnings. Raises SlotApiError."""
    replaced = ""
    holder = target.project if target.project_id != project.pk else None
    if holder is not None and target.status == ShuttleSlot.Status.RESERVED:
        if not replace:
            msg = (
                f"Slot {target.grid_position} is held by project "
                f"{project_label(holder)}; pass replace to take it"
            )
            raise SlotApiError(msg, HTTPStatus.CONFLICT)
        replaced = project_label(holder)
    try:
        warning = target.reserve(project, None) or ""
    except ValueError as exc:
        raise SlotApiError(str(exc), HTTPStatus.CONFLICT) from exc
    return replaced, warning
