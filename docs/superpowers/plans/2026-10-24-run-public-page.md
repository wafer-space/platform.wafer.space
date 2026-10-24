# Public run page and provisional manifest.csv (#456) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A public page per shuttle at `/runs/<name>/` listing the run's
details, capacity and public projects, and `/runs/<name>/manifest.csv` in
the `ws-runN` `data/manifest.csv` format, live while the run is open.

**Architecture:** One service module, `shuttles/services/public_run.py`,
turns a shuttle into plain-value dataclasses (`RunSummary`) and writes the
CSV from them; the reticle-package writer shares its column constant. Three
login-free views in `shuttles/views_public.py` under a new `runs` URL
namespace render the summary; the rule for which shuttles are public lives
on the `Shuttle` model next to the open/closed rule.

**Tech Stack:** Django 5.2, pytest-django, factory-boy, Bootstrap 5
templates, uv, ruff, mypy, djlint.

**Spec:** `docs/superpowers/specs/2026-10-24-run-public-page-design.md`.

## Global Constraints

- URLs: `/runs/`, `/runs/<name>/`, `/runs/<name>/manifest.csv`; namespace
  `runs`, names `list`, `detail`, `manifest`.
- A shuttle has a public page iff `is_test_only` is False and its status is
  one of `open`, `full`, `locked`, `production`, `completed`.
- Projects on a run: `shuttle.projects` with `archived_at` NULL and status
  not `cancelled`, ordered by `project_id`. Only `is_public=True` ones are
  named; the rest are counted.
- CSV header, exactly and in this order:
  `CODE,PROJECT,SLOT_SIZE,TOP,SHA256,LAYOUT,VISIBILITY,PROJECT_DETAILS,REPOSITORY`.
  Rows: public projects only. `VISIBILITY` is `Public`. `LAYOUT` is empty.
  `TOP`/`SHA256` filled only when the latest finished check passed.
- Precheck column header: "Precheck (latest revision)". Cell words:
  "Passed", "Failed", "No finished check".
- Private count wording: "N private project(s) also on this run".
- Summary cache: key `public-run:<name>`, 60 seconds, default cache.
- Repo rules: no `# noqa` / `# type: ignore`; explicit shuttle names in
  tests (never ShuttleFactory's sequence, never G801-G803 which are
  migration-seeded); `from __future__ import annotations`; lines ≤ 88;
  keyword-only booleans; before every commit run
  `make lint-fix && make lint && make type-check && make test`, and
  `uv run pre-commit run --files <templates>` for any template touched.
  Read the gate's exit status before committing; never chain the commit
  onto the gate.
- Commit messages end with the attribution lines given in the session's
  system reminder.

---

## File Structure

| File | Responsibility |
|------|----------------|
| `wafer_space/shuttles/models.py` | `ShuttleQuerySet.publicly_listed()`, `Shuttle.is_publicly_listed` (Task 1) |
| `wafer_space/shuttles/services/public_run.py` | `MANIFEST_COLUMNS`, `RunProjectRow`, `SizeCapacity`, `RunSummary`, `run_projects`, `build_summary`, `get_summary`, `write_manifest` (Tasks 2-3) |
| `wafer_space/shuttles/services/reticle_package.py` | imports `MANIFEST_COLUMNS` instead of its own list (Task 2) |
| `wafer_space/shuttles/views_public.py` | `RunListView`, `RunDetailView`, `RunManifestView` (Task 4) |
| `wafer_space/shuttles/urls_public.py` | `runs` namespace (Task 4) |
| `config/urls.py` | mounts `runs/` (Task 4) |
| `wafer_space/shuttles/templates/shuttles/run_detail.html` | the run page (Task 4) |
| `wafer_space/shuttles/templates/shuttles/_precheck_verdict.html` | three-state badge (Task 4) |
| `wafer_space/shuttles/templates/shuttles/run_list.html` | `/runs/` (Task 5) |
| `wafer_space/templates/base.html` | navbar "Runs" link (Task 5) |
| `wafer_space/shuttles/templates/shuttles/_shuttle_state.html` | "Run page" falls back to the platform page (Task 5) |
| `wafer_space/shuttles/templates/shuttles/detail.html` | staff "Public page" button (Task 5) |
| `wafer_space/core/tests/test_robots_txt.py` | `/runs/G803/` crawlable (Task 5) |
| `wafer_space/shuttles/tests/test_public_run.py` | service tests (Tasks 2-3) |
| `wafer_space/shuttles/tests/test_views_public.py` | view tests (Tasks 4-5) |
| `wafer_space/shuttles/tests/test_models.py` | listed-rule tests (Task 1) |
| `docs/public_run_pages.md`, `docs/README.md` | the CSV contract (Task 6) |

---

### Task 1: The "has a public page" rule on `Shuttle`

**Files:**
- Modify: `wafer_space/shuttles/models.py` (after `ShuttleQuerySet.open_to_users`, and after `Shuttle.closed_reason`)
- Test: `wafer_space/shuttles/tests/test_models.py` (append)

**Interfaces:**
- Produces: `ShuttleQuerySet.publicly_listed(self) -> ShuttleQuerySet`;
  `Shuttle.is_publicly_listed` property -> `bool`;
  `Shuttle.PUBLICLY_LISTED_STATUSES: tuple[str, ...]`.

- [ ] **Step 1: Write the failing tests**

Append to `wafer_space/shuttles/tests/test_models.py`:

```python
@pytest.mark.django_db
class TestPubliclyListed:
    """Which shuttles get a public run page (#456)."""

    @pytest.mark.parametrize(
        "status",
        [
            Shuttle.Status.OPEN,
            Shuttle.Status.FULL,
            Shuttle.Status.LOCKED,
            Shuttle.Status.IN_PRODUCTION,
            Shuttle.Status.COMPLETED,
        ],
    )
    def test_announced_runs_are_listed(self, status: str) -> None:
        shuttle = Shuttle.objects.create(name="G894", description="x", status=status)

        assert shuttle.is_publicly_listed
        assert shuttle in Shuttle.objects.publicly_listed()

    @pytest.mark.parametrize(
        "status", [Shuttle.Status.PLANNING, Shuttle.Status.CANCELLED]
    )
    def test_unannounced_runs_are_hidden(self, status: str) -> None:
        shuttle = Shuttle.objects.create(name="G895", description="x", status=status)

        assert not shuttle.is_publicly_listed
        assert shuttle not in Shuttle.objects.publicly_listed()

    def test_test_only_shuttle_is_hidden(self) -> None:
        shuttle = Shuttle.objects.create(
            name="G896", description="x", status=Shuttle.Status.OPEN, is_test_only=True
        )

        assert not shuttle.is_publicly_listed
        assert shuttle not in Shuttle.objects.publicly_listed()
```

Check the file's existing imports already include `pytest` and `Shuttle`
(they do; add nothing if so).

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest wafer_space/shuttles/tests/test_models.py -k PubliclyListed -v`
Expected: FAIL with `AttributeError: ... has no attribute 'is_publicly_listed'`.

- [ ] **Step 3: Implement the rule**

In `wafer_space/shuttles/models.py`, inside `ShuttleQuerySet`, after
`open_to_users`:

```python
    def publicly_listed(self) -> ShuttleQuerySet:
        """Shuttles with a public run page (#456).

        Must agree with Shuttle.is_publicly_listed.
        """
        return self.filter(
            is_test_only=False, status__in=Shuttle.PUBLICLY_LISTED_STATUSES
        )
```

Inside `Shuttle`, right after the `Status` inner class:

```python
    # Statuses whose run has been announced, so it gets a public page (#456).
    # Planning runs are not public yet; cancelled runs never happened.
    PUBLICLY_LISTED_STATUSES: tuple[str, ...] = (
        Status.OPEN,
        Status.FULL,
        Status.LOCKED,
        Status.IN_PRODUCTION,
        Status.COMPLETED,
    )
```

After `closed_reason`:

```python
    @property
    def is_publicly_listed(self) -> bool:
        """True when this run has a public page at /runs/<name>/ (#456).

        A test-only shuttle is never manufactured, so it has none.
        ShuttleQuerySet.publicly_listed must agree with this.
        """
        return (
            not self.is_test_only and self.status in self.PUBLICLY_LISTED_STATUSES
        )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest wafer_space/shuttles/tests/test_models.py -k PubliclyListed -v`
Expected: 8 PASS.

- [ ] **Step 5: Gate and commit**

Run `make lint-fix && make lint && make type-check && make test` in the
background; read its exit status; only then:

```bash
git add wafer_space/shuttles/models.py wafer_space/shuttles/tests/test_models.py
git commit -m "feat(shuttles): a shuttle knows whether it has a public run page (#456)"
```

---

### Task 2: Summary rows and the manifest writer

**Files:**
- Create: `wafer_space/shuttles/services/public_run.py`
- Modify: `wafer_space/shuttles/services/reticle_package.py:62-85`
- Create: `wafer_space/shuttles/tests/test_public_run.py`

**Interfaces:**
- Consumes: `Project.latest_file_manufacturable` (`bool | None`),
  `Project.latest_file_finished_check` (`ManufacturabilityCheck | None`),
  `ManufacturabilityCheck.output_gds_sha256`, `ProjectFile.top_cell`,
  `SlotSize` from `wafer_space.core.enums`.
- Produces:
  - `MANIFEST_COLUMNS: tuple[str, ...]`
  - `RunProjectRow` (frozen dataclass; fields `code, name, slot_size,
    slot_size_label, manufacturable: bool | None, top_cell, sha256,
    details, repository_url`; method `manifest_row() -> list[str]`)
  - `SizeCapacity` (frozen; `slot_size, label, total, projects`;
    property `remaining`)
  - `RunSummary` (frozen; `public_rows: tuple[RunProjectRow, ...]`,
    `private_count: int`, `capacity: tuple[SizeCapacity, ...]`;
    properties `total_slots`, `total_projects`)
  - `run_projects(shuttle) -> QuerySet[Project]`
  - `build_summary(shuttle) -> RunSummary`
  - `write_manifest(summary, out: IO[str]) -> None`

- [ ] **Step 1: Write the failing tests**

Create `wafer_space/shuttles/tests/test_public_run.py`:

```python
"""Rows and manifest.csv of the public run page (#456)."""

from __future__ import annotations

import csv
import io

import pytest
from django.utils import timezone

from wafer_space.core.enums import SlotSize
from wafer_space.projects.models import ManufacturabilityCheck
from wafer_space.projects.models import Project
from wafer_space.projects.tests.factories import ManufacturabilityCheckFactory
from wafer_space.projects.tests.factories import ProjectFactory
from wafer_space.projects.tests.factories import ProjectFileFactory
from wafer_space.shuttles.models import Shuttle
from wafer_space.shuttles.models import ShuttleSlot
from wafer_space.shuttles.services.public_run import MANIFEST_COLUMNS
from wafer_space.shuttles.services.public_run import build_summary
from wafer_space.shuttles.services.public_run import write_manifest
from wafer_space.shuttles.tests.factories import ShuttleFactory

pytestmark = pytest.mark.django_db

WS_RUN2_HEADER = (
    "CODE",
    "PROJECT",
    "SLOT_SIZE",
    "TOP",
    "SHA256",
    "LAYOUT",
    "VISIBILITY",
    "PROJECT_DETAILS",
    "REPOSITORY",
)
SHA256 = "ab" * 32


@pytest.fixture
def shuttle() -> Shuttle:
    """A run with two full slots and one quarter slot."""
    shuttle = ShuttleFactory(name="G893", description="Run 93")
    sizes = [SlotSize.FULL, SlotSize.FULL, SlotSize.QUARTER]
    for column, size in enumerate(sizes):
        ShuttleSlot.objects.create(
            shuttle=shuttle,
            row=0,
            column=column,
            slot_size=size,
            status=ShuttleSlot.Status.AVAILABLE,
        )
    return shuttle


def finished_check(
    project: Project, *, passed: bool, top_cell: str = "chip_top"
) -> None:
    """Give the project an active file whose latest finished check is decided."""
    project_file = ProjectFileFactory(
        project=project, is_active=True, top_cell=top_cell
    )
    ManufacturabilityCheckFactory(
        project=project,
        project_file=project_file,
        status=ManufacturabilityCheck.Status.FINISHED,
        is_manufacturable=passed,
        output_gds_sha256=SHA256,
    )


def test_manifest_columns_are_the_ws_run2_header() -> None:
    assert MANIFEST_COLUMNS == WS_RUN2_HEADER


def test_public_project_row(shuttle: Shuttle) -> None:
    project = ProjectFactory(
        shuttle=shuttle,
        project_id="PUBL",
        name="Public chip",
        description="A *chip*",
        repository_url="https://github.com/x/y",
        slot_size=SlotSize.QUARTER,
        is_public=True,
    )
    finished_check(project, passed=True)

    (row,) = build_summary(shuttle).public_rows

    assert (row.code, row.name, row.slot_size, row.slot_size_label) == (
        "PUBL",
        "Public chip",
        "0p5x0p5",
        "0.5×0.5",
    )
    assert (row.manufacturable, row.top_cell, row.sha256) == (
        True,
        "chip_top",
        SHA256,
    )
    assert (row.details, row.repository_url) == ("A *chip*", "https://github.com/x/y")


def test_manifest_row_follows_column_order(shuttle: Shuttle) -> None:
    project = ProjectFactory(
        shuttle=shuttle, project_id="PUBL", name="P", is_public=True
    )
    finished_check(project, passed=True)

    (row,) = build_summary(shuttle).public_rows

    assert row.manifest_row() == [
        "PUBL",
        "P",
        "1x1",
        "chip_top",
        SHA256,
        "",
        "Public",
        project.description,
        "",
    ]


@pytest.mark.parametrize("passed", [False, None])
def test_top_and_sha_are_empty_unless_the_check_passed(
    shuttle: Shuttle, *, passed: bool | None
) -> None:
    project = ProjectFactory(shuttle=shuttle, project_id="PUBL", is_public=True)
    if passed is not None:
        finished_check(project, passed=passed)

    (row,) = build_summary(shuttle).public_rows

    assert (row.manufacturable, row.top_cell, row.sha256) == (passed, "", "")


def test_private_projects_are_counted_not_named(shuttle: Shuttle) -> None:
    ProjectFactory(shuttle=shuttle, project_id="PRIV", name="Secret", is_public=False)
    ProjectFactory(shuttle=shuttle, project_id="PUBL", name="Open", is_public=True)

    summary = build_summary(shuttle)

    assert [row.code for row in summary.public_rows] == ["PUBL"]
    assert summary.private_count == 1


def test_archived_and_cancelled_projects_are_not_on_the_run(
    shuttle: Shuttle,
) -> None:
    ProjectFactory(
        shuttle=shuttle, project_id="ARCH", is_public=True, archived_at=timezone.now()
    )
    ProjectFactory(
        shuttle=shuttle,
        project_id="CANC",
        is_public=True,
        status=Project.Status.CANCELLED,
    )
    ProjectFactory(shuttle=shuttle, project_id="PRIV", is_public=False)

    summary = build_summary(shuttle)

    assert summary.public_rows == ()
    assert (summary.private_count, summary.total_projects) == (1, 1)


def test_rows_are_ordered_by_code(shuttle: Shuttle) -> None:
    ProjectFactory(shuttle=shuttle, project_id="ZZZZ", is_public=True)
    ProjectFactory(shuttle=shuttle, project_id="AAAA", is_public=True)

    assert [r.code for r in build_summary(shuttle).public_rows] == ["AAAA", "ZZZZ"]


def test_capacity_per_size_counts_every_project(shuttle: Shuttle) -> None:
    ProjectFactory(shuttle=shuttle, project_id="PUB1", slot_size="1x1", is_public=True)
    ProjectFactory(shuttle=shuttle, project_id="PRI1", slot_size="1x1", is_public=False)
    ProjectFactory(shuttle=shuttle, project_id="PRI2", slot_size="1x1", is_public=False)

    summary = build_summary(shuttle)
    by_size = {c.slot_size: c for c in summary.capacity}

    assert [c.slot_size for c in summary.capacity] == [s.value for s in SlotSize]
    assert (by_size["1x1"].total, by_size["1x1"].projects) == (2, 3)
    assert by_size["1x1"].remaining == 0  # never negative
    assert (by_size["0p5x0p5"].total, by_size["0p5x0p5"].remaining) == (1, 1)
    assert (summary.total_slots, summary.total_projects) == (3, 3)


def test_write_manifest_has_the_header_and_only_public_rows(
    shuttle: Shuttle,
) -> None:
    ProjectFactory(shuttle=shuttle, project_id="PRIV", is_public=False)
    ProjectFactory(shuttle=shuttle, project_id="PUBL", is_public=True)
    out = io.StringIO()

    write_manifest(build_summary(shuttle), out)

    rows = list(csv.reader(io.StringIO(out.getvalue())))
    assert rows[0] == list(MANIFEST_COLUMNS)
    assert [r[0] for r in rows[1:]] == ["PUBL"]
    assert "PRIV" not in out.getvalue()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest wafer_space/shuttles/tests/test_public_run.py -v`
Expected: collection error, `ModuleNotFoundError: wafer_space.shuttles.services.public_run`.

- [ ] **Step 3: Write the service**

Create `wafer_space/shuttles/services/public_run.py`:

```python
"""The public run page and its provisional manifest.csv (#456).

Before a run is manufactured there is no ws-runN repository, so this module
builds, from the platform's own data, what that repository's README table
and data/manifest.csv would say today: the public projects on the run and
the slots per size. Everything is reduced to plain-value dataclasses so the
HTML page and the CSV read the same rows and the result can be cached.
"""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from typing import IO

from django.db.models import QuerySet

from wafer_space.core.enums import SlotSize
from wafer_space.projects.models import Project
from wafer_space.shuttles.models import Shuttle

# The header of ws-run2/data/manifest.csv, in its order. The reticle package
# writes the same columns; consumers (ws-run-reports) read them by name.
MANIFEST_COLUMNS: tuple[str, ...] = (
    "CODE",
    "PROJECT",
    "SLOT_SIZE",
    "TOP",
    "SHA256",
    "LAYOUT",
    "VISIBILITY",
    "PROJECT_DETAILS",
    "REPOSITORY",
)

SUMMARY_CACHE_SECONDS = 60


@dataclass(frozen=True)
class RunProjectRow:
    """One public project as the run page and manifest.csv show it."""

    code: str
    name: str
    slot_size: str
    slot_size_label: str
    manufacturable: bool | None
    top_cell: str
    sha256: str
    details: str
    repository_url: str

    def manifest_row(self) -> list[str]:
        """This project as a manifest.csv row, in MANIFEST_COLUMNS order.

        LAYOUT is empty: there is no layout file before tapeout.
        """
        return [
            self.code,
            self.name,
            self.slot_size,
            self.top_cell,
            self.sha256,
            "",
            "Public",
            self.details,
            self.repository_url,
        ]


@dataclass(frozen=True)
class SizeCapacity:
    """Slots of one size: how many exist and how many projects want one."""

    slot_size: str
    label: str
    total: int
    projects: int

    @property
    def remaining(self) -> int:
        """Slots not yet spoken for; never negative."""
        return max(self.total - self.projects, 0)


@dataclass(frozen=True)
class RunSummary:
    """Everything the run page shows, as plain values."""

    public_rows: tuple[RunProjectRow, ...]
    private_count: int
    capacity: tuple[SizeCapacity, ...]

    @property
    def total_slots(self) -> int:
        return sum(c.total for c in self.capacity)

    @property
    def total_projects(self) -> int:
        return sum(c.projects for c in self.capacity)


def run_projects(shuttle: Shuttle) -> QuerySet[Project]:
    """The projects on a run: not archived, not cancelled, by code."""
    return (
        shuttle.projects.filter(archived_at__isnull=True)
        .exclude(status=Project.Status.CANCELLED)
        .order_by("project_id")
    )


def _row_for(project: Project) -> RunProjectRow:
    manufacturable = project.latest_file_manufacturable
    check = project.latest_file_finished_check
    top_cell = ""
    sha256 = ""
    if manufacturable and check is not None:
        top_cell = check.project_file.top_cell
        sha256 = check.output_gds_sha256
    return RunProjectRow(
        code=project.project_id,
        name=project.name,
        slot_size=project.slot_size,
        slot_size_label=str(SlotSize(project.slot_size).label),
        manufacturable=manufacturable,
        top_cell=top_cell,
        sha256=sha256,
        details=project.description,
        repository_url=project.repository_url,
    )


def build_summary(shuttle: Shuttle) -> RunSummary:
    """Compute the run page's rows and capacity from the database."""
    projects = list(run_projects(shuttle))
    slot_totals = Counter(shuttle.slots.values_list("slot_size", flat=True))
    project_totals = Counter(project.slot_size for project in projects)
    capacity = tuple(
        SizeCapacity(
            slot_size=size.value,
            label=str(size.label),
            total=slot_totals[size.value],
            projects=project_totals[size.value],
        )
        for size in SlotSize
    )
    public_rows = tuple(_row_for(p) for p in projects if p.is_public)
    return RunSummary(
        public_rows=public_rows,
        private_count=len(projects) - len(public_rows),
        capacity=capacity,
    )


def write_manifest(summary: RunSummary, out: IO[str]) -> None:
    """Write manifest.csv for the public projects of a run."""
    writer = csv.writer(out)
    writer.writerow(MANIFEST_COLUMNS)
    for row in summary.public_rows:
        writer.writerow(row.manifest_row())
```

(`get_summary` and the cache import arrive in Task 3; importing `cache`
now would fail the lint gate as unused.)

- [ ] **Step 4: Share the column list with the reticle package**

In `wafer_space/shuttles/services/reticle_package.py`, add the import after
the other `wafer_space.shuttles` imports:

```python
from wafer_space.shuttles.services.public_run import MANIFEST_COLUMNS
```

and replace the literal header list in `write_manifest_and_copy_layout`:

```python
    with (output_path / "manifest.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(MANIFEST_COLUMNS)
```

Delete the nine-line list it replaces. Keep the docstring.

- [ ] **Step 5: Run the tests to verify they pass**

Run:

```bash
uv run pytest wafer_space/shuttles/tests/test_public_run.py \
  wafer_space/shuttles/tests/test_reticle_package_service.py -v
```

Expected: all PASS. `test_reticle_package_service.py` proves the header did
not change.

- [ ] **Step 6: Gate and commit**

Gate as in Task 1 Step 5, then:

```bash
git add wafer_space/shuttles/services/public_run.py \
  wafer_space/shuttles/services/reticle_package.py \
  wafer_space/shuttles/tests/test_public_run.py
git commit -m "feat(shuttles): rows and manifest.csv of a run's public projects (#456)"
```

---

### Task 3: Cache the summary for a minute

**Files:**
- Modify: `wafer_space/shuttles/services/public_run.py` (append)
- Test: `wafer_space/shuttles/tests/test_public_run.py` (append)

**Interfaces:**
- Produces: `get_summary(shuttle: Shuttle) -> RunSummary` (cached);
  `summary_cache_key(shuttle: Shuttle) -> str`.

- [ ] **Step 1: Write the failing tests**

Append to `wafer_space/shuttles/tests/test_public_run.py` (add
`from django.core.cache import cache` and
`from wafer_space.shuttles.services.public_run import get_summary` to the
imports):

```python
@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


def test_get_summary_is_cached_for_a_minute(shuttle: Shuttle) -> None:
    ProjectFactory(shuttle=shuttle, project_id="PUBL", is_public=True)
    first = get_summary(shuttle)
    ProjectFactory(shuttle=shuttle, project_id="LATE", is_public=True)

    second = get_summary(shuttle)

    assert second is not None
    assert [r.code for r in second.public_rows] == ["PUBL"]
    assert second == first


def test_get_summary_recomputes_after_the_cache_is_cleared(
    shuttle: Shuttle,
) -> None:
    get_summary(shuttle)
    ProjectFactory(shuttle=shuttle, project_id="LATE", is_public=True)
    cache.clear()

    assert [r.code for r in get_summary(shuttle).public_rows] == ["LATE"]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest wafer_space/shuttles/tests/test_public_run.py -k get_summary -v`
Expected: FAIL with `ImportError: cannot import name 'get_summary'`.

- [ ] **Step 3: Implement**

Add `from django.core.cache import cache` to the imports of
`wafer_space/shuttles/services/public_run.py` (after `from typing import
IO`), then append:

```python
def summary_cache_key(shuttle: Shuttle) -> str:
    return f"public-run:{shuttle.name}"


def get_summary(shuttle: Shuttle) -> RunSummary:
    """The run's summary, at most SUMMARY_CACHE_SECONDS old.

    An anonymous page costs about three queries per project (latest file,
    latest finished check); the cache keeps crawlers from repeating that
    every second. The HTML page and the CSV share the cached rows, so they
    never disagree.
    """
    key = summary_cache_key(shuttle)
    summary: RunSummary | None = cache.get(key)
    if summary is None:
        summary = build_summary(shuttle)
        cache.set(key, summary, SUMMARY_CACHE_SECONDS)
    return summary
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest wafer_space/shuttles/tests/test_public_run.py -v`
Expected: all PASS.

- [ ] **Step 5: Gate and commit**

```bash
git add wafer_space/shuttles/services/public_run.py \
  wafer_space/shuttles/tests/test_public_run.py
git commit -m "feat(shuttles): cache a run's public summary for a minute (#456)"
```

---

### Task 4: The run page and the CSV endpoint

**Files:**
- Create: `wafer_space/shuttles/views_public.py`
- Create: `wafer_space/shuttles/urls_public.py`
- Modify: `config/urls.py` (after the `shuttles/` line)
- Create: `wafer_space/shuttles/templates/shuttles/run_detail.html`
- Create: `wafer_space/shuttles/templates/shuttles/_precheck_verdict.html`
- Create: `wafer_space/shuttles/tests/test_views_public.py`

**Interfaces:**
- Consumes: `Shuttle.objects.publicly_listed()` (Task 1),
  `get_summary`, `write_manifest` (Tasks 2-3), the `shuttle_deadline`
  inclusion tag and `shuttles/_shuttle_state.html` include (existing), the
  `markdown` filter from `markdown_tags` (existing, projects app).
- Produces: URL names `runs:detail` and `runs:manifest` taking `name`;
  `runs:list` is routed here but its view and template are Task 5. To keep
  this task's URL file final, define the `list` route now and create a
  minimal `RunListView` in this task; Task 5 fills in its template.

- [ ] **Step 1: Write the failing tests**

Create `wafer_space/shuttles/tests/test_views_public.py`:

```python
"""The public run pages at /runs/ (#456): no login, public projects only."""

from __future__ import annotations

import csv
import datetime
import io
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from django.core.cache import cache
from django.urls import reverse

from wafer_space.projects.models import ManufacturabilityCheck
from wafer_space.projects.tests.factories import ManufacturabilityCheckFactory
from wafer_space.projects.tests.factories import ProjectFactory
from wafer_space.projects.tests.factories import ProjectFileFactory
from wafer_space.shuttles.models import Shuttle
from wafer_space.shuttles.services.public_run import MANIFEST_COLUMNS
from wafer_space.shuttles.tests.test_shuttle_state_display import visible_text

if TYPE_CHECKING:
    from django.test import Client

pytestmark = pytest.mark.django_db

# 16 Dec 2099 23:59:59 AoE.
FUTURE_DEADLINE = datetime.datetime(2099, 12, 17, 11, 59, 59, tzinfo=datetime.UTC)
RUN_PAGE = "https://wafer.space/ws-run97/"


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture
def run() -> Shuttle:
    """An open run with one public and one private project."""
    shuttle = Shuttle.objects.create(
        name="G897",
        description="GF180MCU Shuttle Run 97",
        status=Shuttle.Status.OPEN,
        submission_deadline=FUTURE_DEADLINE,
        technology_node="180nm",
        foundry="GlobalFoundries",
    )
    public = ProjectFactory(
        shuttle=shuttle,
        project_id="PUBL",
        name="Public chip",
        description="Has a **bold** claim",
        repository_url="https://github.com/x/public",
        is_public=True,
    )
    project_file = ProjectFileFactory(project=public, is_active=True, top_cell="top")
    ManufacturabilityCheckFactory(
        project=public,
        project_file=project_file,
        status=ManufacturabilityCheck.Status.FINISHED,
        is_manufacturable=True,
        output_gds_sha256="cd" * 32,
    )
    ProjectFactory(
        shuttle=shuttle,
        project_id="PRIV",
        name="Secret chip",
        description="Nobody may know",
        repository_url="https://github.com/x/secret",
        is_public=False,
    )
    return shuttle


def detail(client: Client, name: str) -> str:
    response = client.get(reverse("runs:detail", kwargs={"name": name}))
    assert response.status_code == HTTPStatus.OK
    return response.content.decode()


def test_anonymous_reader_sees_the_public_project(client: Client, run: Shuttle) -> None:
    text = visible_text(detail(client, "G897"))

    assert "PUBL" in text
    assert "Public chip" in text
    assert "https://github.com/x/public" in detail(client, "G897")


def test_description_is_rendered_as_markdown(client: Client, run: Shuttle) -> None:
    assert "<strong>bold</strong>" in detail(client, "G897")


def test_private_project_is_counted_but_never_named(
    client: Client, run: Shuttle
) -> None:
    content = detail(client, "G897")

    for secret in ("PRIV", "Secret chip", "Nobody may know", "x/secret"):
        assert secret not in content
    assert "1 private project also on this run" in visible_text(content)


def test_precheck_column_names_the_revision_and_verdict(
    client: Client, run: Shuttle
) -> None:
    text = visible_text(detail(client, "G897"))

    assert "Precheck (latest revision)" in text
    assert "Passed" in text


def test_page_shows_run_details_and_deadline(client: Client, run: Shuttle) -> None:
    content = detail(client, "G897")
    text = visible_text(content)

    assert "Shuttle ID G897" in text  # <dt>Shuttle ID</dt><dd>G897</dd>
    assert "180nm" in text
    assert "GlobalFoundries" in text
    assert 'data-shuttle-deadline' in content
    assert "16 December 2099 @ 11:59 PM AoE" in text


def test_page_shows_capacity_per_size(client: Client, run: Shuttle) -> None:
    text = visible_text(detail(client, "G897"))

    # No ShuttleSlot rows in this fixture: 0 slots, 2 projects, 0 remaining.
    assert "0 slots" in text
    assert "2 projects" in text


def test_page_links_the_manifest(client: Client, run: Shuttle) -> None:
    assert reverse("runs:manifest", kwargs={"name": "G897"}) in detail(client, "G897")


def test_closed_run_links_its_website_page(client: Client) -> None:
    Shuttle.objects.create(
        name="G898",
        description="Past run",
        status=Shuttle.Status.COMPLETED,
        website_url=RUN_PAGE,
    )

    assert RUN_PAGE in detail(client, "G898")


@pytest.mark.parametrize(
    ("status", "is_test_only"),
    [
        (Shuttle.Status.PLANNING, False),
        (Shuttle.Status.CANCELLED, False),
        (Shuttle.Status.OPEN, True),
    ],
)
def test_hidden_shuttles_are_not_found(
    client: Client, status: str, *, is_test_only: bool
) -> None:
    Shuttle.objects.create(
        name="G899", description="x", status=status, is_test_only=is_test_only
    )

    for url_name in ("runs:detail", "runs:manifest"):
        response = client.get(reverse(url_name, kwargs={"name": "G899"}))
        assert response.status_code == HTTPStatus.NOT_FOUND


def test_unknown_shuttle_is_not_found(client: Client) -> None:
    response = client.get(reverse("runs:detail", kwargs={"name": "G889"}))

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_manifest_csv_has_the_header_and_public_rows_only(
    client: Client, run: Shuttle
) -> None:
    response = client.get(reverse("runs:manifest", kwargs={"name": "G897"}))

    assert response.status_code == HTTPStatus.OK
    assert response["Content-Type"] == "text/csv; charset=utf-8"
    rows = list(csv.reader(io.StringIO(response.content.decode())))
    assert rows[0] == list(MANIFEST_COLUMNS)
    assert [r[0] for r in rows[1:]] == ["PUBL"]
    by_name = dict(zip(rows[0], rows[1], strict=True))
    assert (by_name["TOP"], by_name["SHA256"], by_name["LAYOUT"]) == (
        "top",
        "cd" * 32,
        "",
    )
    assert by_name["VISIBILITY"] == "Public"
    assert "PRIV" not in response.content.decode()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest wafer_space/shuttles/tests/test_views_public.py -v`
Expected: every test FAILS with `NoReverseMatch: 'runs' is not a registered namespace`.

- [ ] **Step 3: Write the views**

Create `wafer_space/shuttles/views_public.py`:

```python
"""Public run pages (#456): no login required, public projects only.

The staff views in views.py manage a shuttle; these show what the ws-runN
repository's README and manifest.csv will say, before that repository
exists. The rows come from services.public_run and are cached there.
"""

from __future__ import annotations

import io
from typing import Any

from django.http import HttpRequest
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.views import View
from django.views.generic import DetailView
from django.views.generic import ListView

from wafer_space.shuttles.models import Shuttle
from wafer_space.shuttles.services.public_run import RunSummary
from wafer_space.shuttles.services.public_run import get_summary
from wafer_space.shuttles.services.public_run import write_manifest


class RunListView(ListView):
    """Every run with a public page, newest first."""

    template_name = "shuttles/run_list.html"
    context_object_name = "shuttles"

    def get_queryset(self) -> Any:
        return Shuttle.objects.publicly_listed().order_by("-name")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        runs: list[tuple[Shuttle, RunSummary]] = [
            (shuttle, get_summary(shuttle)) for shuttle in context["shuttles"]
        ]
        context["runs"] = runs
        return context


class RunDetailView(DetailView):
    """One run: details, capacity, public projects."""

    template_name = "shuttles/run_detail.html"
    context_object_name = "shuttle"
    slug_field = "name"
    slug_url_kwarg = "name"

    def get_queryset(self) -> Any:
        # A hidden shuttle (planning, cancelled, test-only) is a 404.
        return Shuttle.objects.publicly_listed()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["summary"] = get_summary(self.object)
        return context


class RunManifestView(View):
    """manifest.csv for the run's public projects."""

    def get(self, request: HttpRequest, name: str) -> HttpResponse:
        shuttle = get_object_or_404(Shuttle.objects.publicly_listed(), name=name)
        out = io.StringIO()
        write_manifest(get_summary(shuttle), out)
        response = HttpResponse(
            out.getvalue(), content_type="text/csv; charset=utf-8"
        )
        response["Content-Disposition"] = (
            f'inline; filename="{shuttle.name}-manifest.csv"'
        )
        return response
```

Create `wafer_space/shuttles/urls_public.py`:

```python
"""URLs of the public run pages (#456), mounted at /runs/."""

from django.urls import path

from . import views_public

app_name = "runs"

urlpatterns = [
    path("", views_public.RunListView.as_view(), name="list"),
    path("<str:name>/", views_public.RunDetailView.as_view(), name="detail"),
    path(
        "<str:name>/manifest.csv",
        views_public.RunManifestView.as_view(),
        name="manifest",
    ),
]
```

In `config/urls.py`, after the `shuttles/` entry:

```python
    path("runs/", include("wafer_space.shuttles.urls_public", namespace="runs")),
```

- [ ] **Step 4: Write the templates**

Create `wafer_space/shuttles/templates/shuttles/_precheck_verdict.html`:

```django
{# The precheck verdict of a project's latest file revision on the public run page (#456). #}
{# Pass manufacturable: True, False or None (no finished check yet). #}
{% if manufacturable is True %}
  <span class="badge bg-success"><i class="bi bi-check-circle" aria-hidden="true"></i> Passed</span>
{% elif manufacturable is False %}
  <span class="badge bg-danger"><i class="bi bi-x-circle" aria-hidden="true"></i> Failed</span>
{% else %}
  <span class="badge bg-light text-muted border">No finished check</span>
{% endif %}
```

Create `wafer_space/shuttles/templates/shuttles/run_detail.html`:

```django
{% extends "base.html" %}

{% load shuttle_dates markdown_tags %}

{% block title %}
  wafer.space Run {{ shuttle.name }}
{% endblock title %}
{% block content %}
  <div class="container mt-4">
    <nav aria-label="breadcrumb">
      <ol class="breadcrumb">
        <li class="breadcrumb-item">
          <a href="{% url 'runs:list' %}">Runs</a>
        </li>
        <li class="breadcrumb-item active" aria-current="page">{{ shuttle.name }}</li>
      </ol>
    </nav>
    <h1>{{ shuttle.description }}</h1>
    <p>{% include "shuttles/_shuttle_state.html" with shuttle=shuttle %}</p>
    {% if shuttle.website_url %}
      <div class="alert alert-info">
        This run has been manufactured. Its final page, with the reticle and
        the layouts, is at <a href="{{ shuttle.website_url }}">{{ shuttle.website_url }}</a>.
      </div>
    {% endif %}
    <div class="row">
      <div class="col-md-6 mb-4">
        <div class="card h-100">
          <div class="card-header">
            <h2 class="h5 mb-0">Run details</h2>
          </div>
          <div class="card-body">
            <dl class="row mb-0">
              <dt class="col-sm-5">Shuttle ID</dt>
              <dd class="col-sm-7">
                {{ shuttle.name }}
              </dd>
              {% if shuttle.technology_node or shuttle.foundry %}
                <dt class="col-sm-5">Process</dt>
                <dd class="col-sm-7">
                  {{ shuttle.foundry }} {{ shuttle.technology_node }}
                </dd>
              {% endif %}
              <dt class="col-sm-5">Slots</dt>
              <dd class="col-sm-7">
                {{ summary.total_slots }} slot{{ summary.total_slots|pluralize }}
                ({% for size in summary.capacity %}{{ size.total }}× {{ size.label }}{% if not forloop.last %}, {% endif %}{% endfor %})
              </dd>
              <dt class="col-sm-5">Projects so far</dt>
              <dd class="col-sm-7">
                {{ summary.total_projects }} project{{ summary.total_projects|pluralize }}
              </dd>
              {% if shuttle.submission_deadline %}
                <dt class="col-sm-5">GDS deadline</dt>
                <dd class="col-sm-7">
                  {% shuttle_deadline shuttle.submission_deadline %}
                </dd>
              {% endif %}
            </dl>
          </div>
        </div>
      </div>
      <div class="col-md-6 mb-4">
        <div class="card h-100">
          <div class="card-header">
            <h2 class="h5 mb-0">Capacity by slot size</h2>
          </div>
          <table class="table table-sm mb-0">
            <thead>
              <tr>
                <th scope="col">Slot size</th>
                <th scope="col" class="text-end">Slots</th>
                <th scope="col" class="text-end">Projects</th>
                <th scope="col" class="text-end">Remaining</th>
              </tr>
            </thead>
            <tbody>
              {% for size in summary.capacity %}
                <tr>
                  <td>{{ size.label }}</td>
                  <td class="text-end">{{ size.total }}</td>
                  <td class="text-end">{{ size.projects }}</td>
                  <td class="text-end">{{ size.remaining }}</td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </div>
    </div>
    <div class="d-flex justify-content-between align-items-center mb-2">
      <h2 class="h4 mb-0">Public projects</h2>
      <a href="{% url 'runs:manifest' shuttle.name %}"
         class="btn btn-outline-secondary btn-sm"><i class="bi bi-download" aria-hidden="true"></i> manifest.csv</a>
    </div>
    <p class="text-muted small">
      Projects whose owners made them public, like the Public Projects table
      of a ws-run repository. The precheck column is the verdict on each
      project's latest file revision.
    </p>
    <div class="table-responsive">
      <table class="table table-striped">
        <thead>
          <tr>
            <th scope="col">Code</th>
            <th scope="col">Project</th>
            <th scope="col">Slot size</th>
            <th scope="col">Precheck (latest revision)</th>
            <th scope="col">Project details</th>
            <th scope="col">Repository</th>
          </tr>
        </thead>
        <tbody>
          {% for row in summary.public_rows %}
            <tr>
              <td><code>{{ row.code }}</code></td>
              <td>{{ row.name }}</td>
              <td>{{ row.slot_size_label }}</td>
              <td>
                {% include "shuttles/_precheck_verdict.html" with manufacturable=row.manufacturable %}
              </td>
              <td>{{ row.details|markdown }}</td>
              <td>
                {% if row.repository_url %}
                  <a href="{{ row.repository_url }}" rel="noopener">{{ row.repository_url }}</a>
                {% endif %}
              </td>
            </tr>
          {% empty %}
            <tr>
              <td colspan="6" class="text-muted">No public projects yet.</td>
            </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
    {% if summary.private_count %}
      <p class="text-muted">
        {{ summary.private_count }} private project{{ summary.private_count|pluralize }}
        also on this run.
      </p>
    {% endif %}
  </div>
{% endblock content %}
```

Then run `uv run pre-commit run --files wafer_space/shuttles/templates/shuttles/run_detail.html wafer_space/shuttles/templates/shuttles/_precheck_verdict.html`
and accept djlint's reformatting (re-run until clean).

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run pytest wafer_space/shuttles/tests/test_views_public.py -v`
Expected: all PASS. If `test_page_shows_capacity_per_size` fails on
wording, fix the template to match the test's phrases ("0 slots",
"2 projects"), not the other way round.

- [ ] **Step 6: Gate and commit**

Gate as in Task 1 Step 5 (it also runs djlint through pre-commit on the
templates), then:

```bash
git add wafer_space/shuttles/views_public.py wafer_space/shuttles/urls_public.py \
  config/urls.py wafer_space/shuttles/templates/shuttles/run_detail.html \
  wafer_space/shuttles/templates/shuttles/_precheck_verdict.html \
  wafer_space/shuttles/tests/test_views_public.py
git commit -m "feat(shuttles): public run page and manifest.csv at /runs/<name>/ (#456)"
```

---

### Task 5: The runs index and the links to the pages

**Files:**
- Create: `wafer_space/shuttles/templates/shuttles/run_list.html`
- Modify: `wafer_space/templates/base.html:92-94` (after the About item)
- Modify: `wafer_space/shuttles/templates/shuttles/_shuttle_state.html:24-30`
- Modify: `wafer_space/shuttles/templates/shuttles/detail.html:139-144`
- Modify: `wafer_space/core/tests/test_robots_txt.py:85`
- Test: `wafer_space/shuttles/tests/test_views_public.py` (append)

**Interfaces:**
- Consumes: `runs:list`, `runs:detail` (Task 4); `context["runs"]` as
  `list[tuple[Shuttle, RunSummary]]` (Task 4's `RunListView`);
  `Shuttle.is_publicly_listed` (Task 1).

- [ ] **Step 1: Write the failing tests**

Append to `wafer_space/shuttles/tests/test_views_public.py` (add
`from wafer_space.users.tests.factories import UserFactory` to the imports):

```python
def test_runs_index_lists_public_runs_only(client: Client, run: Shuttle) -> None:
    Shuttle.objects.create(
        name="G896", description="Test only", status=Shuttle.Status.OPEN,
        is_test_only=True,
    )

    response = client.get(reverse("runs:list"))

    assert response.status_code == HTTPStatus.OK
    content = response.content.decode()
    assert reverse("runs:detail", kwargs={"name": "G897"}) in content
    assert "G896" not in content
    assert "2 projects" in visible_text(content)


def test_navbar_links_the_runs_index(client: Client) -> None:
    content = client.get(reverse("home")).content.decode()

    assert reverse("runs:list") in content


def test_shuttle_state_links_the_platform_page_when_no_website_page(
    client: Client, run: Shuttle
) -> None:
    """#350's "Run page" link falls back to /runs/<name>/ (#456)."""
    project = run.projects.get(project_id="PUBL")
    client.force_login(project.user)

    content = client.get(project.get_absolute_url()).content.decode()

    assert reverse("runs:detail", kwargs={"name": "G897"}) in content
    assert "Run page" in visible_text(content)


def test_shuttle_state_prefers_the_website_page(client: Client) -> None:
    shuttle = Shuttle.objects.create(
        name="G898", description="Past", status=Shuttle.Status.COMPLETED,
        website_url=RUN_PAGE,
    )
    project = ProjectFactory(shuttle=shuttle, project_id="OLDP")
    client.force_login(project.user)

    content = client.get(project.get_absolute_url()).content.decode()

    assert RUN_PAGE in content
    assert reverse("runs:detail", kwargs={"name": "G898"}) not in content


def test_staff_detail_page_links_the_public_page(client: Client, run: Shuttle) -> None:
    client.force_login(UserFactory(is_staff=True))

    content = client.get(
        reverse("shuttles:detail", kwargs={"name": "G897"})
    ).content.decode()

    assert reverse("runs:detail", kwargs={"name": "G897"}) in content
```

In `wafer_space/core/tests/test_robots_txt.py`, change the parametrize line
of `test_public_pages_are_crawlable` to:

```python
@pytest.mark.parametrize("path", ["/", "/about/", "/legal/tos/", "/runs/G803/"])
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```bash
uv run pytest wafer_space/shuttles/tests/test_views_public.py \
  wafer_space/core/tests/test_robots_txt.py -v
```

Expected: the five new tests FAIL (`TemplateDoesNotExist:
shuttles/run_list.html` for the index; the link assertions fail); the
robots test for `/runs/G803/` already PASSES (nothing disallows `/runs/`),
which is the point of pinning it.

- [ ] **Step 3: Write the index template**

Create `wafer_space/shuttles/templates/shuttles/run_list.html`:

```django
{% extends "base.html" %}

{% block title %}
  wafer.space Runs
{% endblock title %}
{% block content %}
  <div class="container mt-4">
    <h1>Runs</h1>
    <p class="text-muted">
      Each run's public projects, while it is open and until its wafer.space
      run page exists.
    </p>
    <div class="row">
      {% for shuttle, summary in runs %}
        <div class="col-md-6 col-lg-4 mb-4">
          <div class="card h-100">
            <div class="card-header">
              <h2 class="h5 mb-0">
                <a href="{% url 'runs:detail' shuttle.name %}">{{ shuttle.description }}</a>
              </h2>
            </div>
            <div class="card-body">
              <p class="card-text">{% include "shuttles/_shuttle_state.html" with shuttle=shuttle %}</p>
              <dl class="row mb-0">
                <dt class="col-sm-6">Shuttle ID</dt>
                <dd class="col-sm-6">
                  {{ shuttle.name }}
                </dd>
                <dt class="col-sm-6">Projects</dt>
                <dd class="col-sm-6">
                  {{ summary.total_projects }} project{{ summary.total_projects|pluralize }}
                  of {{ summary.total_slots }} slot{{ summary.total_slots|pluralize }}
                </dd>
              </dl>
            </div>
          </div>
        </div>
      {% empty %}
        <div class="col-12">
          <div class="alert alert-info">No runs yet.</div>
        </div>
      {% endfor %}
    </div>
  </div>
{% endblock content %}
```

- [ ] **Step 4: Add the links**

In `wafer_space/templates/base.html`, after the About `<li>`:

```django
                <li class="nav-item">
                  <a class="nav-link" href="{% url 'runs:list' %}">Runs</a>
                </li>
```

In `wafer_space/shuttles/templates/shuttles/_shuttle_state.html`, replace
the `website_url` block with:

```django
  {% if shuttle.website_url %}
    <a href="{{ shuttle.website_url }}"
       target="_blank"
       rel="noopener"
       class="small ms-1">Run page <i class="bi bi-box-arrow-up-right"
    aria-hidden="true"></i></a>
  {% elif shuttle.is_publicly_listed %}
    {# No wafer.space page yet: the platform's own run page stands in (#456). #}
    <a href="{% url 'runs:detail' shuttle.name %}" class="small ms-1">Run page</a>
  {% endif %}
```

In `wafer_space/shuttles/templates/shuttles/detail.html`, in the Actions
`div` before "Back to List":

```django
      {% if shuttle.is_publicly_listed %}
        <a href="{% url 'runs:detail' shuttle.name %}"
           class="btn btn-outline-secondary">Public page</a>
      {% endif %}
```

Run `uv run pre-commit run --files` on the four templates and accept
djlint's reformatting.

- [ ] **Step 5: Run the tests to verify they pass**

Run:

```bash
uv run pytest wafer_space/shuttles/tests/test_views_public.py \
  wafer_space/shuttles/tests/test_shuttle_state_display.py \
  wafer_space/core/tests/test_robots_txt.py -v
```

Expected: all PASS. `test_shuttle_state_display.py` guards #350's existing
behaviour (website link when set) against the fallback.

- [ ] **Step 6: Gate and commit**

```bash
git add wafer_space/shuttles/templates/shuttles/run_list.html \
  wafer_space/templates/base.html \
  wafer_space/shuttles/templates/shuttles/_shuttle_state.html \
  wafer_space/shuttles/templates/shuttles/detail.html \
  wafer_space/core/tests/test_robots_txt.py \
  wafer_space/shuttles/tests/test_views_public.py
git commit -m "feat(shuttles): runs index, navbar link and run-page fallback links (#456)"
```

---

### Task 6: Document the CSV contract

**Files:**
- Create: `docs/public_run_pages.md`
- Modify: `docs/README.md:30-36` (Features table)

- [ ] **Step 1: Write the document**

Create `docs/public_run_pages.md`:

```markdown
# Public run pages

Issue #456. Design: `superpowers/specs/2026-10-24-run-public-page-design.md`.

Once a run is manufactured its public projects are published in a
`wafer-space/ws-runN` repository (README table plus `data/manifest.csv`),
and `ws-run-reports` builds <https://wafer.space/ws-runN/> from it. Until
then the platform shows the same information live.

## URLs

| URL | What |
|-----|------|
| `/runs/` | every run with a public page, newest first |
| `/runs/<shuttle>/` | the run page, e.g. `/runs/G803/` |
| `/runs/<shuttle>/manifest.csv` | the provisional `manifest.csv` |

No login. A shuttle has a page when it is not test-only and its status is
`open`, `full`, `locked`, `production` or `completed`; planning and
cancelled shuttles return 404. The rule is `Shuttle.is_publicly_listed`.

## What is shown

- Run details: shuttle ID, process, slots per size, projects so far, the
  GDS deadline (AoE, local time, countdown), CrowdSupply and run-page links.
- Public projects, ordered by code: code, name, slot size, the precheck
  verdict of the **latest file revision** (Passed / Failed / No finished
  check), description (Markdown) and repository.
- The number of private projects; nothing else about them.

A project is "on the run" when it is not archived and not cancelled. All
such projects count towards capacity ("projects" and "remaining", per slot
size); only public ones are named.

## The CSV contract

Header, exactly:

```text
CODE,PROJECT,SLOT_SIZE,TOP,SHA256,LAYOUT,VISIBILITY,PROJECT_DETAILS,REPOSITORY
```

- One row per **public** project, like the real `data/manifest.csv`, which
  holds no private rows. `VISIBILITY` is always `Public`.
- `TOP` and `SHA256` are the top cell and output-layout checksum of the
  latest finished check when it passed; empty otherwise.
- `LAYOUT` is always empty: there is no layout file before tapeout.
- `SLOT_SIZE` uses the platform values `1x1`, `1x0p5`, `0p5x1`, `0p5x0p5`.
- The column list is `MANIFEST_COLUMNS` in
  `wafer_space/shuttles/services/public_run.py`; the reticle package writes
  the same columns.
- The rows are cached for 60 seconds per shuttle, so the CSV may lag a
  change by up to a minute.
```

- [ ] **Step 2: Index it**

Add to the Features table in `docs/README.md`:

```markdown
| [Public Run Pages](public_run_pages.md) | `/runs/<shuttle>/` and the provisional `manifest.csv` for ws-run-reports |
```

- [ ] **Step 3: Gate and commit**

Run `uv run pre-commit run --files docs/public_run_pages.md docs/README.md`
(trailing whitespace, end of file, detect-secrets), then:

```bash
git add docs/public_run_pages.md docs/README.md
git commit -m "docs: the public run pages and their manifest.csv contract (#456)"
```

---

## Finishing

- Run the full gate once more on the branch head:
  `make lint-fix && make lint && make type-check && make test`.
- Start `make runserver` and open `http://localhost:8081/runs/` and
  `/runs/G803/` with no session (private window), then
  `/runs/G803/manifest.csv`; check the private count, the deadline
  countdown and that the CSV opens in a spreadsheet with nine columns.
- Push with `git push origin issue/456-run-public-page` and open the PR with
  the issue's three bullets as the checklist and the spec's decisions D3
  (what counts as a slot taken) and D5 (private codes hidden) called out for
  Tim's confirmation.

## Review focus

1. **No private data leaks.** `test_private_project_is_counted_but_never_named`
   and the CSV test check name, code, description and repository. Keep both
   when the template changes.
2. **Precheck semantics.** The column is the latest revision's verdict
   (`latest_file_manufacturable`), never `Project.status`
   (`CLAUDE.md`, "MANUFACTURABLE vs SUBMITTED").
3. **The header constant.** `reticle_package.py` must import
   `MANIFEST_COLUMNS`, not keep a copy.
4. **Hidden shuttles 404** on both the page and the CSV, through the
   queryset, not an `if` in the view.
