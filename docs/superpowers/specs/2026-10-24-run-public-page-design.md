# Public page per run, before the `ws-runN` repository exists (#456): design

Date: 2026-10-24. Author: Claude (session "platform.wafer.space run public
page"). Reviewer: Tim.

## What the issue asks for

Issue #456: once a run is manufactured, `wafer-space/ws-runN` holds a README
(shuttle ID, process, slot counts, reticle picture, a **Public Projects**
table) and `data/manifest.csv`, and `ws-run-reports` builds
<https://wafer.space/ws-runN/> from it. While a run is open (Run 3, G803,
today) none of that exists, so nothing shows which projects are on the run.

Wanted, per shuttle, live, on platform.wafer.space:

1. the run's details: shuttle ID, process, slots sold and still available,
   deadlines (#349 already renders deadlines);
2. the **public** projects on the run so far, with the Public Projects
   columns (code, project, slot size, project details, repository) plus
   whether the project has a passing manufacturability check;
3. the same data as CSV in the `data/manifest.csv` format with fixed column
   names, so `ws-run-reports` can build provisional run pages from it.

Only projects their owners made public are named (the `VISIBILITY` column);
private projects may be counted without being named.

## Facts the design rests on

Verified on 2026-10-24 against the repositories.

- `ws-run2/data/manifest.csv` header, in this order:
  `CODE,PROJECT,SLOT_SIZE,TOP,SHA256,LAYOUT,VISIBILITY,PROJECT_DETAILS,REPOSITORY`.
  It has 40 rows and every one is `Public`: private projects are **not** in
  the CSV, only in the README table (as `Private`). `ws-run1`'s header has
  the same nine names in a different order; consumers read by name.
- This repository already writes that exact header in
  `wafer_space/shuttles/services/reticle_package.py`
  (`write_manifest_and_copy_layout`). The two writers must share the column
  list.
- The shuttles app is staff-only end to end: every view in
  `wafer_space/shuttles/views.py` uses `StaffRequiredMixin`, and
  `robots.txt` disallows `/shuttles/` (test in
  `wafer_space/core/tests/test_robots_txt.py` pins the exact disallow set
  and the crawlable set `/`, `/about/`, `/legal/tos/`).
- Project visibility is `Project.is_public`; descriptions are Markdown,
  rendered by the `markdown` filter in
  `wafer_space/projects/templatetags/markdown_tags.py` (raw HTML stripped).
- "Manufacturable" is a property of a file revision
  (`docs/manufacturable_vs_submitted.md`). `Project.latest_file_manufacturable`
  is `True`/`False`/`None` for the latest revision; `latest_file_finished_check`
  is the check that decided it (an unsaved placeholder, `pk` is None, when
  there is none). Any precheck status shown must name the revision.
- Slot capacity comes from `ShuttleSlot` rows (`shuttle.slots`), one per
  grid position with a `slot_size`; G803 has 54 (18 `1x1`, 18 `1x0p5`,
  9 `0p5x1`, 9 `0p5x0p5`, `docs/shuttle_creation.md`). On an open run no
  slot is reserved: slots are assigned by staff after the deadline, so
  "reserved" counts say nothing about demand. Projects on a run are
  `shuttle.projects` (`Project.shuttle` FK, `related_name="projects"`).
- Shuttle state words and links come from one include,
  `wafer_space/shuttles/templates/shuttles/_shuttle_state.html` (#320,
  #350, #438); deadlines from the `shuttle_deadline` inclusion tag (#349).
  `Shuttle.website_url` holds the wafer.space run page when one exists
  (G801, G802; none for G803).
- A test-only shuttle (`is_test_only`, G800) is never manufactured and must
  never appear in manifests.
- The cache backend is LocMem in every environment (`config/settings`).

## Decisions (each one is an assumption Tim can overturn)

**D1. URL: a new public `runs` namespace, not the staff `shuttles` pages.**

- `/runs/` lists the public runs.
- `/runs/<shuttle name>/` is the run page, e.g. `/runs/G803/`.
- `/runs/<shuttle name>/manifest.csv` is the CSV.

Why: `/shuttles/<name>/` is the staff detail page (cost fields, management
buttons) and `robots.txt` disallows `/shuttles/`; reusing it would mean
splitting one template by `is_staff` and loosening the robots rule. The
issue calls these "runs" and the website uses `ws-runN`. The views live in
the shuttles app (`wafer_space/shuttles/views_public.py`,
`wafer_space/shuttles/urls_public.py`), mounted from `config/urls.py` with
namespace `runs`. Nothing is added to `robots.txt`; `/runs/` is crawlable
and the robots test gains `/runs/G803/` in its crawlable set.

Alternative rejected: `/shuttles/<name>/public/`. It keeps one namespace but
reads oddly and needs a robots `Allow:` carve-out.

**D2. Which shuttles have a public page.** Every shuttle except a test-only
one, a `planning` one and a `cancelled` one; the others 404. Closed runs
(G801 `completed`, G802 `production`) get a page too, so the URL scheme is
uniform and #350's link can point at the platform page when no website page
exists yet. When `website_url` is set, the page says the final run page is
on wafer.space and links to it.

**D3. Which projects are on the run.** `shuttle.projects` that are not
archived (`archived_at` is NULL) and not `cancelled`. All of them count
towards capacity; only those with `is_public=True` are named. Projects are
ordered by `project_id` (the code), as the README table is.

Assumption: a created project counts as a slot taken even before it has a
file or a CrowdSupply order number, because the platform does not record
payment. The page therefore says "projects" and "remaining", not "sold".
If Tim wants "sold" to mean "has a CrowdSupply order number"
(`crowd_supply_order_id` non-empty), that is a one-line filter change in
the service and a wording change on the page; the plan notes where.

**D4. Capacity, per slot size.** For each `SlotSize`: total slots
(`shuttle.slots` of that size), projects of that size (per D3), and
remaining = max(total − projects, 0). The header also shows the overall
totals in the README's style, e.g. "54 slots (18× 1×1, 18× 1×0.5, 9× 0.5×1,
9× 0.5×0.5)".

**D5. The table.** Columns: Code, Project, Slot size, Precheck (latest
revision), Project details, Repository. One row per public project. Below
the table: "N private projects are also on this run" (N from D3 minus the
public ones), or nothing when N is 0. Private projects' codes are **not**
shown, unlike the post-tapeout README: before tapeout an owner may not want
even the code known, and the issue only asks that they be counted.

The precheck cell is one of: "Passed" (green), "Failed" (red), "No finished
check" (grey), from `latest_file_manufacturable` (`True`/`False`/`None`).
The column header names the revision, as `CLAUDE.md` requires.

**D6. The CSV.** Exactly the nine `manifest.csv` columns in the `ws-run2`
order, one row per **public** project, matching the real `manifest.csv`
(which holds no private rows). `VISIBILITY` is therefore always `Public`.
`TOP` and `SHA256` come from the latest finished check when it passed
(`check.project_file.top_cell`, `check.output_gds_sha256`); otherwise empty.
`LAYOUT` is always empty: there is no layout file to point at. No extra
column: "fixed column names" means the consumer can treat the provisional
and final files alike. Served as `text/csv; charset=utf-8`, inline, from
the same rows as the HTML table.

The column list becomes one constant, `MANIFEST_COLUMNS`, that
`reticle_package.write_manifest_and_copy_layout` also writes, so the two
files cannot drift.

**D7. Reticle picture.** Out of scope: there is no layout before tapeout.
Nothing on the page stands in for it.

**D8. Caching.** The rows are plain-value dataclasses, computed once per
request by the service and cached for 60 seconds per shuttle in the default
(LocMem) cache, keyed `public-run:<shuttle name>`. Without this every
anonymous hit costs about three queries per project (latest file, latest
finished check). `cache_page` is not used because the navbar differs for
signed-in users. Sixty seconds is "live" for the issue's purpose; the HTML
and the CSV share the cached rows, so they never disagree.

**D9. Links to the page.** The navbar gets a "Runs" link (to `/runs/`),
visible to everyone. `_shuttle_state.html` links "Run page" to
`website_url` when set, as today; when it is empty it links to the
platform run page instead, so every project page and the projects list
reach the open run's page. The staff shuttle detail page gets a "Public
page" button.

**D10. Out of scope.** Changes in `ws-run-reports` to consume the CSV; a
`ws-runN`-style README download; Tiny Tapeout-style per-project pages;
sitemaps. The CSV URL and columns are the contract this page offers.

## Components

### Service: `wafer_space/shuttles/services/public_run.py`

```python
MANIFEST_COLUMNS: tuple[str, ...] = (
    "CODE", "PROJECT", "SLOT_SIZE", "TOP", "SHA256", "LAYOUT",
    "VISIBILITY", "PROJECT_DETAILS", "REPOSITORY",
)

@dataclass(frozen=True)
class RunProjectRow:
    code: str
    name: str
    slot_size: str            # SlotSize value, e.g. "1x0p5"
    slot_size_label: str      # SlotSize label, e.g. "1×0.5"
    manufacturable: bool | None  # latest revision; None = no finished check
    top_cell: str             # "" unless manufacturable
    sha256: str               # "" unless manufacturable
    details: str              # Markdown source
    repository_url: str

    def manifest_row(self) -> list[str]: ...  # MANIFEST_COLUMNS order

@dataclass(frozen=True)
class SizeCapacity:
    slot_size: str
    label: str
    total: int
    projects: int
    remaining: int

@dataclass(frozen=True)
class RunSummary:
    public_rows: tuple[RunProjectRow, ...]
    private_count: int
    capacity: tuple[SizeCapacity, ...]   # SlotSize order
    total_slots: int
    total_projects: int

def is_publicly_listed(shuttle: Shuttle) -> bool
def listed_shuttles() -> ShuttleQuerySet            # for /runs/
def run_projects(shuttle: Shuttle) -> QuerySet[Project]   # D3, ordered by code
def build_summary(shuttle: Shuttle) -> RunSummary   # uncached
def get_summary(shuttle: Shuttle) -> RunSummary     # 60 s cache
def write_manifest(summary: RunSummary, fileobj) -> None
```

The service imports models only (services may import models and tasks).
`reticle_package.py` imports `MANIFEST_COLUMNS` from it.

### Views: `wafer_space/shuttles/views_public.py`

- `RunListView(ListView)`: `listed_shuttles()`, template
  `shuttles/run_list.html`.
- `RunDetailView(DetailView)`: `slug_field = "name"`, queryset
  `listed_shuttles()` (so a hidden shuttle 404s), context `summary`
  from `get_summary`, template `shuttles/run_detail.html`.
- `RunManifestView(View)`: same lookup, returns the CSV.

No login mixin anywhere.

### URLs

`wafer_space/shuttles/urls_public.py`, `app_name = "runs"`, names `list`,
`detail`, `manifest`. `config/urls.py` adds
`path("runs/", include("wafer_space.shuttles.urls_public", namespace="runs"))`.

### Templates

- `shuttles/run_list.html`: one row per listed shuttle: name, description,
  `_shuttle_state.html`, projects / slots.
- `shuttles/run_detail.html`: heading "wafer.space Run: G803" with the
  description; a details list (shuttle ID, process from
  `technology_node`/`foundry`, slot totals, deadline via `shuttle_deadline`,
  CrowdSupply and website links); a capacity table (D4); the projects
  table (D5); the private count; a "Download manifest.csv" link.
- `shuttles/_precheck_verdict.html`: the three-state badge for D5.

### Tests

- `wafer_space/shuttles/tests/test_public_run.py`: service rows, filters
  (private, archived, cancelled, test-only), capacity arithmetic, manifest
  row order equals `MANIFEST_COLUMNS`, cache key behaviour.
- `wafer_space/shuttles/tests/test_views_public.py`: anonymous 200 on list,
  detail and CSV; 404 for planning, cancelled and test-only shuttles; CSV
  header and only-public rows; private count wording; deadline include
  present; links from D9.
- `wafer_space/core/tests/test_robots_txt.py`: `/runs/G803/` crawlable.
- `wafer_space/shuttles/tests/test_reticle_package_service.py` keeps passing
  unchanged (same header).

### Documentation

`docs/public_run_pages.md`: the URLs, who is listed, the CSV contract
(columns, `Public` only, empty `LAYOUT`, 60 s staleness) for the
`ws-run-reports` maintainer. Linked from `docs/index.rst`.

## Error handling

- Unknown or hidden shuttle name: 404 from the queryset.
- A project whose latest finished check passed but whose check row lacks
  `output_gds_sha256` or whose file lacks `top_cell`: the row still appears,
  with empty `TOP`/`SHA256`; nothing raises.
- Cache unavailable: `cache.get_or_set` falls through to computing; no
  special handling.

## Success criteria

1. Anonymous `GET /runs/G803/` returns 200 and names every public,
   non-archived, non-cancelled project on G803 with code, name, slot size,
   precheck verdict for the latest revision, details and repository.
2. No private project's name, code, description or repository appears in
   the HTML or the CSV; the HTML states how many private projects there are.
3. `GET /runs/G803/manifest.csv` returns `text/csv` whose header is exactly
   `MANIFEST_COLUMNS` and whose rows are the public projects.
4. `GET /runs/G800/` (test-only) and a planning shuttle return 404.
5. The page shows the GDS deadline through the #349 include and the slot
   totals per size with projects and remaining.
6. `reticle_package` still writes the same header, from the shared constant.
7. `make lint-fix && make lint && make type-check && make test` pass; djlint
   passes on the new templates.
