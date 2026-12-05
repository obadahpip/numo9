/**
 * Sample sheets data and an in-memory sheets API (L-01) for the vitest and Playwright suites —
 * the same answers as backend/numo9/sheets/api.py, with the same cell-level merge (simplified).
 */
import type { Cells, StoredCell } from "./engine/cells";
import type { JsonValue } from "./engine/values";
import type {
  ImportReport,
  PatchAnswer,
  PatchChange,
  SheetVersion,
  TabData,
  TabSummary,
  TemplateSummary,
  Workbook,
} from "./api";

export const ORG = "maple";
export const WORKBOOK_ID = "5f0c2a8e-3b1d-4c55-9a7e-2d4f6b8c1a01";
export const LEAD_TAB = "a1b2c3d4-0000-4000-8000-000000000001";
export const RATES_TAB = "a1b2c3d4-0000-4000-8000-000000000002";

export const LEAD_CELLS: Cells = {
  A1: "Account",
  B1: "Code",
  C1: "Prior year",
  D1: "Unadjusted",
  A2: "Cash",
  B2: "1000",
  C2: 18420,
  D2: { v: 21050, z: "number" },
  A3: "Accounts receivable",
  B3: "1100",
  C3: { v: 42310, c: { text: "Agrees to the Dec 2025 audited FS", by: "S. Tremblay" } },
  D3: { v: 38900, z: "number" },
  A4: "Total",
  D4: { f: "=SUM(D2:D3)", v: 59950, z: "number" },
  D5: { f: "=D4*Rates!A1", v: 7793.5 },
};

export function tabSummary(id: string, name: string, position: number): TabSummary {
  return { id, name, position, frozen_rows: 0, frozen_cols: 0, col_widths: {} };
}

export const NEW_WORKBOOK_ID = "b7c8d9e0-0000-4000-8000-000000000042";
export const COPY_WORKBOOK_ID = "b7c8d9e0-0000-4000-8000-000000000043";

/** The gallery (L-03-T08): two built-ins, a practice template and an organisation one. */
export const TEMPLATES: TemplateSummary[] = [
  {
    id: "7e000000-0000-4000-8000-000000000001",
    name: "Lead schedule",
    description: "Trial balance by account group: prior balance, movement, balance, checks.",
    category: "lead_schedule",
    scope: "builtin",
    owner: "",
    version: {
      id: "7e000000-0000-4000-8000-000000000101",
      number: 1,
      published_at: "2026-12-01T09:00:00Z",
      notes: "",
    },
    tabs: ["Lead schedule"],
    preview: [
      ["Lead schedule", "", "", ""],
      ["{{organisation}}", "", "", ""],
      ["Period", "{{period_start}}", "{{period_end}}", "Book: {{book}}"],
    ],
  },
  {
    id: "7e000000-0000-4000-8000-000000000002",
    name: "Bank reconciliation",
    description: "Ledger balance vs bank statement with deposits in transit and cheques.",
    category: "bank_rec",
    scope: "builtin",
    owner: "",
    version: {
      id: "7e000000-0000-4000-8000-000000000102",
      number: 2,
      published_at: "2026-12-01T09:00:00Z",
      notes: "",
    },
    tabs: ["Bank reconciliation"],
    preview: [["Bank reconciliation", "", "", ""]],
  },
  {
    id: "7e000000-0000-4000-8000-000000000003",
    name: "Year-end accruals",
    description: "The practice's accruals working paper.",
    category: "other",
    scope: "practice",
    owner: "North Star CPA",
    version: {
      id: "7e000000-0000-4000-8000-000000000103",
      number: 4,
      published_at: "2026-11-20T09:00:00Z",
      notes: "",
    },
    tabs: ["Accruals"],
    preview: [["Accruals", "", "", ""]],
  },
  {
    id: "7e000000-0000-4000-8000-000000000004",
    name: "Our inventory count",
    description: "",
    category: "other",
    scope: "organisation",
    owner: "Maple & Pine Supply Co.",
    version: {
      id: "7e000000-0000-4000-8000-000000000104",
      number: 1,
      published_at: "2026-10-02T09:00:00Z",
      notes: "",
    },
    tabs: ["Count"],
    preview: [["Count", "", "", ""]],
  },
];

export function workbookBody(overrides: Partial<Workbook> = {}): Workbook {
  return {
    id: WORKBOOK_ID,
    name: "Lead schedule — Dec 2026",
    period_start: "2026-12-01",
    period_end: "2026-12-31",
    tags: ["Year-end"],
    template_origin: "",
    version: 1,
    read_only: false,
    updated_at: "2026-12-03T14:02:00Z",
    updated_by: "Sam Tremblay",
    url: `/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`,
    tabs: [tabSummary(LEAD_TAB, "Lead schedule", 0), tabSummary(RATES_TAB, "Rates", 1)],
    ...overrides,
  };
}

interface FakeTab extends TabSummary {
  cells: Cells;
  version: number;
  changes: { version: number; cells: string[]; by: string }[];
}

/** Workbooks of the sheets list (L-01-T14). */
export function listedWorkbooks(): (Workbook & { tab_count: number })[] {
  return [
    { ...workbookBody(), tab_count: 2 },
    {
      ...workbookBody({
        id: "5f0c2a8e-3b1d-4c55-9a7e-2d4f6b8c1a02",
        name: "Bank lead — RBC chequing",
        period_start: "2026-11-01",
        period_end: "2026-11-30",
        tags: ["Bank"],
        updated_by: "Ana Nguyen",
      }),
      tab_count: 1,
    },
    {
      ...workbookBody({
        id: "5f0c2a8e-3b1d-4c55-9a7e-2d4f6b8c1a03",
        name: "CCA continuity 2026",
        period_start: "2026-01-01",
        period_end: "2026-12-31",
        tags: ["Year-end", "Tax"],
        template_origin: "CCA continuity",
      }),
      tab_count: 3,
    },
  ];
}

/** The list endpoint's filters (q, period, tag, template), like numo9.sheets.api. */
export function listAnswer(url: string) {
  const params = new URL(url, "http://x").searchParams;
  const all = listedWorkbooks();
  let rows = all;
  const q = params.get("q")?.toLowerCase();
  if (q) rows = rows.filter((w) => w.name.toLowerCase().includes(q));
  const period = params.get("period");
  if (period) {
    const start = `${period}-01`;
    const end = `${period}-31`;
    rows = rows.filter((w) => (w.period_start ?? "") <= end && (w.period_end ?? "") >= start);
  }
  const tag = params.get("tag")?.toLowerCase();
  if (tag) rows = rows.filter((w) => w.tags.some((t) => t.toLowerCase() === tag));
  const template = params.get("template");
  if (template === "blank") rows = rows.filter((w) => !w.template_origin);
  else if (template) rows = rows.filter((w) => w.template_origin === template);
  return {
    results: rows,
    count: rows.length,
    tags: [...new Set(all.flatMap((w) => w.tags))].sort(),
    templates: ["CCA continuity"],
  };
}

/** A stateful sheets API: GET / PATCH tabs, patches with versions and conflicts. */
export class FakeSheetsServer {
  readonly tabs = new Map<string, FakeTab>();
  readonly patches: { tab: string; base: number; changes: PatchChange[] }[] = [];
  workbook = workbookBody();
  /** The server's value of ledger formulas (L-02): formula text → value. */
  ledger: Record<string, JsonValue> = {
    '=GL("5000","2026-01-01","2026-12-31")': 2400,
    '=GL("5000","2026-01-01","2026-12-31","tax")': 2400,
    '=GLBAL("1000","2026-12-31")': 2584.6,
  };
  ledgerVersion = "12.0.445.v1";
  refreshes = 0;
  /** L-03: the gallery, the version timeline and sign-offs. */
  templates: TemplateSummary[] = TEMPLATES.map((t) => ({ ...t }));
  versions: SheetVersion[] = [
    {
      id: "c0ffee00-0000-4000-8000-000000000001",
      number: 1,
      reason: "save_point",
      note: "Before adjusting entries",
      by: "Dana Lee",
      at: "2026-12-04T17:15:00Z",
      tabs: ["Lead schedule", "Rates"],
    },
  ];
  instantiated: { version: string; body: unknown }[] = [];
  restored: string[] = [];
  /** L-04: the import report the next import answers with. */
  imports = 0;
  importReport: ImportReport = {
    unsupported: [
      {
        tab: "Lead schedule",
        cell: "G2",
        formula: "=INDEX(B2:B3,1)",
        reason: "functions",
        functions: ["INDEX"],
      },
      { tab: "Lead schedule", cell: "H2", formula: "=SUM(B:B)", reason: "syntax", functions: [] },
    ],
    truncated: [],
  };
  /** Who the browser signs in as (self-review is refused). */
  me = "Dana Lee";

  /** A journal is posted: new ledger version and new server values (L-02-T09 tests). */
  post(values: Record<string, JsonValue>): void {
    this.ledgerVersion = `${this.ledgerVersion}+`;
    Object.assign(this.ledger, values);
  }

  constructor(lead: Cells = LEAD_CELLS) {
    this.tabs.set(LEAD_TAB, {
      ...tabSummary(LEAD_TAB, "Lead schedule", 0),
      cells: { ...lead },
      version: 3,
      changes: [],
    });
    this.tabs.set(RATES_TAB, {
      ...tabSummary(RATES_TAB, "Rates", 1),
      cells: { A1: 0.13 },
      version: 1,
      changes: [],
    });
  }

  /** Someone else saves a cell (for conflict tests). */
  saveAs(tab: string, cell: string, value: StoredCell | null, by: string): void {
    const fake = this.tabs.get(tab)!;
    if (value === null) delete fake.cells[cell];
    else fake.cells[cell] = value;
    fake.version += 1;
    fake.changes.push({ version: fake.version, cells: [cell], by });
  }

  handle(method: string, url: string, body: unknown): { status: number; body: unknown } {
    const path = new URL(url, "http://x").pathname;
    if (/\/tabs$/.test(path) && method === "POST") {
      const name = (body as { name: string }).name;
      if ([...this.tabs.values()].some((t) => t.name.toLowerCase() === name.toLowerCase())) {
        return { status: 400, body: { name: [`This workbook already has a tab named ${name}.`] } };
      }
      const id = `a1b2c3d4-0000-4000-8000-${String(this.tabs.size + 1).padStart(12, "0")}`;
      const fake: FakeTab = {
        ...tabSummary(id, name, this.tabs.size),
        cells: {},
        version: 0,
        changes: [],
      };
      this.tabs.set(id, fake);
      this.syncTabs();
      return { status: 201, body: this.summary(fake) };
    }
    const tabMatch = /\/tabs\/([^/]+)(\/patch)?$/.exec(path);
    if (tabMatch) {
      const fake = this.tabs.get(tabMatch[1]!);
      if (!fake) return { status: 404, body: { detail: "Not found." } };
      if (tabMatch[2])
        return {
          status: 200,
          body: this.patch(fake, body as { base_version: number; changes: PatchChange[] }),
        };
      if (method === "DELETE") {
        if (this.tabs.size <= 1) {
          return {
            status: 409,
            body: { code: "sheets.sheet.last", detail: "A workbook keeps at least one tab." },
          };
        }
        this.tabs.delete(fake.id);
        this.syncTabs();
        return { status: 204, body: null };
      }
      if (method === "PATCH") {
        const change = body as Partial<TabSummary>;
        if (change.position !== undefined) {
          const ordered = [...this.tabs.values()]
            .sort((a, b) => a.position - b.position)
            .filter((t) => t !== fake);
          ordered.splice(change.position, 0, fake);
          ordered.forEach((t, i) => (t.position = i));
          delete change.position;
        }
        Object.assign(fake, change);
        this.syncTabs();
        return { status: 200, body: this.summary(fake) };
      }
      return { status: 200, body: this.data(fake) };
    }
    if (/\/sheets\/import$/.test(path) && method === "POST") {
      this.imports += 1;
      const created = workbookBody({
        id: NEW_WORKBOOK_ID,
        name: "Lead schedule FY2026",
        url: `/o/${ORG}/accounting/sheets/${NEW_WORKBOOK_ID}`,
      });
      return { status: 201, body: { ...created, report: this.importReport } };
    }
    if (/\/sheets\/templates$/.test(path)) {
      return { status: 200, body: { results: this.templates, count: this.templates.length } };
    }
    const instantiate = /\/sheets\/templates\/([^/]+)\/instantiate$/.exec(path);
    if (instantiate && method === "POST") {
      const template = this.templates.find((t) => t.version.id === instantiate[1]);
      if (!template) return { status: 404, body: { detail: "There's no such template." } };
      const input = body as { name?: string; period_end: string };
      this.instantiated.push({ version: instantiate[1]!, body });
      const created = workbookBody({
        id: NEW_WORKBOOK_ID,
        name: input.name || `${template.name} — ${input.period_end}`,
        template_origin: template.name,
        url: `/o/${ORG}/accounting/sheets/${NEW_WORKBOOK_ID}`,
      });
      return { status: 201, body: { ...created, unresolved: [] } };
    }
    if (/\/versions$/.test(path)) {
      if (method === "POST") {
        const note = String((body as { note?: string }).note ?? "").trim();
        if (!note) return { status: 400, body: { note: ["Say why you're saving this version."] } };
        const version: SheetVersion = {
          id: `c0ffee00-0000-4000-8000-${String(this.versions.length + 1).padStart(12, "0")}`,
          number: this.versions.length + 1,
          reason: "save_point",
          note,
          by: this.me,
          at: "2026-12-05T10:00:00Z",
          tabs: this.workbook.tabs.map((t) => t.name),
        };
        this.versions.unshift(version);
        return { status: 201, body: version };
      }
      return { status: 200, body: { results: this.versions } };
    }
    const restore = /\/versions\/([^/]+)\/restore$/.exec(path);
    if (restore && method === "POST") {
      const version = this.versions.find((v) => v.id === restore[1]);
      if (!version) return { status: 404, body: { detail: "There's no such version." } };
      this.restored.push(version.id);
      const copy = workbookBody({
        id: COPY_WORKBOOK_ID,
        name: `${this.workbook.name} (v${version.number})`,
        url: `/o/${ORG}/accounting/sheets/${COPY_WORKBOOK_ID}`,
      });
      return { status: 201, body: copy };
    }
    if (/\/signoff$/.test(path) && method === "POST") {
      const role = (body as { role: "prepared" | "reviewed" }).role;
      const current = this.workbook.signoffs ?? { prepared: null, reviewed: null };
      if (role === "reviewed" && current.prepared?.by === this.me) {
        return {
          status: 409,
          body: {
            code: "sheets.signoff.self_review",
            detail: "You prepared this sheet: someone else has to review it.",
          },
        };
      }
      this.workbook = {
        ...this.workbook,
        signoffs: { ...current, [role]: { by: this.me, at: "2026-12-05T11:02:00Z" } },
      };
      return { status: 200, body: this.workbook };
    }
    if (/\/refresh$/.test(path) && method === "POST") {
      this.refreshes += 1;
      const tabs = [...this.tabs.values()].map((fake) => {
        const values: Record<string, JsonValue> = {};
        for (const [where, cell] of Object.entries(fake.cells)) {
          if (typeof cell === "object" && cell.f && cell.f in this.ledger) {
            values[where] = this.ledger[cell.f]!;
            fake.cells[where] = { ...cell, v: values[where] };
          }
        }
        return { id: fake.id, values };
      });
      return {
        status: 200,
        body: {
          ledger_version: this.ledgerVersion,
          refreshed_at: "2026-12-05T10:00:00Z",
          ledger_cells: tabs.reduce((n, t) => n + Object.keys(t.values).length, 0),
          tabs,
        },
      };
    }
    if (/\/ledger-status$/.test(path)) {
      const seen = new URL(url, "http://x").searchParams.get("version") ?? "";
      return {
        status: 200,
        body: { ledger_version: this.ledgerVersion, stale: !!seen && seen !== this.ledgerVersion },
      };
    }
    if (/\/sheets\/[^/]+$/.test(path)) {
      this.syncTabs();
      return { status: 200, body: this.workbook };
    }
    return { status: 404, body: { detail: "Not found." } };
  }

  private summary(fake: FakeTab): TabSummary {
    const { id, name, position, frozen_rows, frozen_cols, col_widths } = fake;
    return { id, name, position, frozen_rows, frozen_cols, col_widths };
  }

  private data(fake: FakeTab): TabData {
    return {
      ...this.summary(fake),
      version: fake.version,
      cells: { ...fake.cells },
      values: {},
      ledger_version: this.ledgerVersion,
    };
  }

  private syncTabs(): void {
    this.workbook = {
      ...this.workbook,
      tabs: [...this.tabs.values()]
        .map((t) => this.summary(t))
        .sort((a, b) => a.position - b.position),
    };
  }

  private patch(
    fake: FakeTab,
    request: { base_version: number; changes: PatchChange[] },
  ): PatchAnswer {
    this.patches.push({ tab: fake.id, base: request.base_version, changes: request.changes });
    const later = fake.changes.filter((c) => c.version > request.base_version);
    const changedBy = new Map<string, string>();
    for (const change of later) for (const cell of change.cells) changedBy.set(cell, change.by);
    const answer: PatchAnswer = {
      version: fake.version,
      applied: [],
      conflicts: [],
      remote: {},
      values: {},
    };
    for (const change of request.changes) {
      const current = fake.cells[change.cell];
      if (
        changedBy.has(change.cell) &&
        !change.force &&
        JSON.stringify(current) !== JSON.stringify(change.set)
      ) {
        answer.conflicts.push({
          cell: change.cell,
          theirs: current ?? null,
          by: changedBy.get(change.cell)!,
          at: "2026-12-03T14:02:00Z",
        });
        continue;
      }
      if (change.set === null) delete fake.cells[change.cell];
      else fake.cells[change.cell] = change.set;
      answer.applied.push(change.cell);
      const set = change.set;
      if (set && typeof set === "object" && set.f && set.f in this.ledger) {
        fake.cells[change.cell] = { ...set, v: this.ledger[set.f]! };
        answer.values[change.cell] = this.ledger[set.f]!;
      }
    }
    if (answer.applied.length) {
      fake.version += 1;
      fake.changes.push({ version: fake.version, cells: answer.applied, by: "You" });
      answer.version = fake.version;
    }
    for (const [cell] of changedBy) {
      if (!answer.applied.includes(cell) && !answer.conflicts.some((c) => c.cell === cell)) {
        answer.remote[cell] = fake.cells[cell] ?? null;
      }
    }
    return answer;
  }
}
