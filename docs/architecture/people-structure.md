# People structure: departments, positions, assignments, org chart (M-02)

M-02-T13 · Phase 3, Component M. How an organisation's structure is modelled, how reporting lines
are kept loop-free over time, how departments become the cost-centre dimension of payroll journal
lines, and how the org chart is drawn. Tables: [data dictionary](../reference/data-dictionary.md#people-department);
frames: [M-02 wireframes](../design/wireframes.md#m-02-departments-positions-org-chart-m-02-t01).

## Model

```
Department (tree: parent) ──< Position (title, FTE, pay grade min–max)
                                   │
Worker ──< WorkerAssignment >──────┘   (effective_from … effective_to, is_primary)
   ▲             │
   └── manager ──┘                     (the worker they report to)
```

- **Department** — `code` (unique in the organisation), `name`, `parent`, `tracking_option`
  (cost centre). Archived = soft delete; refused while people hold its positions (today or later)
  or it has live sub-departments.
- **Position** — a job in a department: `title` (unique in the department), `fte` (budgeted
  headcount, e.g. 6.0 pickers), `pay_grade_min` / `pay_grade_max`.
- **WorkerAssignment** — who holds which position, reporting to whom, from when to when. One
  **primary** assignment per worker per day (database exclusion constraint); **secondary** (matrix)
  assignments may overlap and are drawn dashed on the chart.

All three are organisation-owned (scoped managers, forced row-level security), audited (scope
`people`) and in the tenant sweep.

## Rules

| Rule | Where | Refusal |
|---|---|---|
| A department never sits under itself or one of its sub-departments | `structure.check_parent` (every save) | `people.department.loop` |
| One primary assignment per worker per day | model + GiST exclusion | `people.assignment.overlap` |
| A new primary assignment closes the current one the day before; earlier starts refused | `assignments.assign` | `people.assignment.backdated` |
| No loops in the manager chain on any day the new line is in force | `assignments.check_manager` | `people.assignment.loop` |
| Archive blocked while held | structure API | 409 `people.department.assigned` / `people.position.assigned` / `people.department.has_children` |
| A cost centre carried by journal lines can't change | `Department.clean` | `people.department.tracking_in_use` |

**Why loops are checked on several days.** Reporting lines change over time. The reporting graph
only changes on the days a primary assignment starts, so `check_manager` walks the chain above the
proposed manager on the new line's start day and on every later change day up to its end. A line
that is fine in March but would close a loop with a change already planned for September is
refused. Walks are bounded by the organisation's head count, so bad data can't hang a request.

**Resolvers.** `reports_to(worker, day)`, `chain_on(worker, day)`, `primary_on(worker, day)`,
`department_of(worker, day)`.

## Departments as a tracking dimension (gap 46)

Journal lines carry tracking as `{category: option}` (C-01 / C-03), and reports filter on it
(`reports.parameters.tracking_filter`, K-01). People is the master of the category
**`department`**: `tracking.department_tracking(worker, day)` returns
`{"department": <tracking_option>}` from the worker's primary position on the pay date. N-05 puts it
on payroll journal lines, so payroll cost appears per department in every report. The options with
their labels (`tracking.tracking_options()`) feed filters and line pickers.

## Org chart

`GET /api/v1/o/<org>/people/org-chart?date=` returns one node per worker with a primary assignment
in force: name, title, department, manager, secondary managers and profile URL. A manager without a
position that day is a root card. The browser lays it out with a small tidy-tree layout of its own
(`frontend/src/people/orgChartLayout.ts`, no d3 dependency): each visible leaf gets a column and
each parent is centred over its children. A node with more than **50** direct reports starts
collapsed. You can zoom, pan, search (matches are highlighted and the managers above them
expanded) and open a profile by clicking a card. The **List** view shows the same tree as nested
lists of links — the accessible alternative. A 500-person chart renders in well under 2 seconds.

## API

| Route | Verbs | Notes |
|---|---|---|
| `people/departments` | GET, POST | flat list with parent, people and position counts; `archived=true` |
| `people/departments/<id>` | GET, PATCH, DELETE | PATCH `parent` moves (answer has `previous_parent` for Undo); DELETE archives |
| `people/departments/<id>/restore` | POST | Undo of an archive |
| `people/positions`, `people/positions/<id>` | GET, POST / GET, PATCH, DELETE | `department` filter; archive blocked while held |
| `people/assignments`, `people/assignments/<id>` | GET, POST / GET, DELETE | `worker` → history; `date` → in force |
| `people/org-chart` | GET | `date` (today by default) |
| `people/workers?department=` | GET | workers whose primary position today is in the department |

Feature keys `payroll.hr_core.read` / `.write`; permissions `hr.worker.view` / `.edit`.
