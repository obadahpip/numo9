import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { GoToOrganisationSlot } from "@/directory/GoToOrganisationSlot";
import { pseudoCatalog } from "@/i18n/pseudo";
import { matchPracticePages } from "@/search/practicePages";
import { ShortcutSheet } from "@/search/ShortcutSheet";
import { IntlWrapper, testFormatMessage, testMessages } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import enCA from "../../messages/en-CA.json";
import frCA from "../../messages/fr-CA.json";
import { json, PRACTICE, TASKS } from "./fixtures";
import { TasksPage } from "./TasksPage";

/**
 * O-06-T12 — i18n, shortcuts in the A-09 help. Acceptance (lint passes): every practiceTasks.*
 * key is in en-CA and translated in fr-CA; the board and the list render in English, French and
 * the +30 % pseudo-locale without hard-coded text and without axe violations; the shortcut sheet
 * (`?`) lists the task board's keys; "tasks" / "tâches" in global search list the page and `g t`
 * opens it from any practice page.
 */

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

type Tree = { [key: string]: string | Tree };
function flat(tree: Tree, prefix = ""): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((all, [key, value]) => {
    const id = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" ? { ...all, [id]: value } : { ...all, ...flat(value, id) };
  }, {});
}

function mockApi() {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname === "/api/v1/practice/tasks")
      return json({ count: TASKS.length, counts: {}, overdue: 1, tasks: TASKS });
    if (url.pathname === "/api/v1/practice/tasks/clients") return json({ clients: [] });
    if (url.pathname === "/api/v1/practice/tasks/assignees") return json({ assignees: [] });
    if (url.pathname.startsWith("/api/v1/practice/groups")) return json({ groups: [] });
    return json({}, 404);
  });
}

afterEach(() => vi.restoreAllMocks());

it("translates every task board message to Canadian French", () => {
  const en = flat(enCA as Tree);
  const fr = flat(frCA as Tree);
  const keys = Object.keys(en).filter(
    (k) =>
      k.startsWith("practiceTasks.") ||
      k.startsWith("palette.sheet.task") ||
      k === "palette.sheet.tasks" ||
      k.startsWith("palette.practicePages.tasks") ||
      k === "shell.practiceNav.tasks" ||
      k === "dashboard.workloadOverdue" ||
      k === "dashboard.workloadTasks",
  );
  expect(keys.length).toBeGreaterThan(110);
  // Same in both languages on purpose: placeholders and symbols only.
  const same = new Set([
    "practiceTasks.card",
    "practiceTasks.progress",
    "practiceTasks.bulk.move",
    "practiceTasks.list.client",
    "practiceTasks.filter.organisation",
    "practiceTasks.panel.description",
    "practiceTasks.panel.source",
    "practiceTasks.list.source",
  ]);
  expect(keys.filter((k) => fr[k] === undefined || (fr[k] === en[k] && !same.has(k)))).toEqual([]);
});

describe.each([
  ["English", "en-CA", enCA],
  ["French", "fr-CA", frCA],
  ["pseudo-locale (+30 %)", "en-CA", pseudoCatalog(testMessages)],
] as [string, string, Record<string, unknown>][])("screens in %s", (name, locale, messages) => {
  it.each(["board", "list"] as const)(
    "the %s renders without axe violations or hard-coded text",
    async (view) => {
      mockApi();
      const { container } = render(
        <IntlWrapper locale={locale} messages={messages}>
          <TasksPage practice={PRACTICE} view={view} />
        </IntlWrapper>,
      );
      await screen.findByRole("heading", { level: 1 });
      if (view === "board") await screen.findAllByRole("region");
      else await screen.findByRole("table");
      await expectNoAxeViolations(container);
      const names =
        view === "board"
          ? screen.getAllByRole("region").map((r) => r.getAttribute("aria-label") ?? "")
          : screen.getAllByRole("columnheader").map((h) => h.textContent ?? "");
      const labelled = names.filter(Boolean);
      if (name.startsWith("pseudo")) expect(labelled.filter((n) => !n.includes("["))).toEqual([]);
      if (name === "French" && view === "board")
        expect(labelled).toContain("En attente du client, 1 tâche");
      if (name === "French" && view === "list") expect(labelled).toContain("Responsable");
    },
    30_000,
  );
});

it("the shortcut sheet lists the task board's keys", async () => {
  render(
    <IntlWrapper>
      <ShortcutSheet open onOpenChange={() => undefined} />
    </IntlWrapper>,
  );
  const table = await screen.findByRole("table", { name: "Practice task board (Tasks page)" });
  for (const text of [
    "New task (focus quick-add)",
    "Next / previous task",
    "Move the task to the previous / next column",
    "Mark done / reopen",
    "Board / list",
  ])
    expect(table).toHaveTextContent(text);
  expect(table).toHaveTextContent("g t");
});

it("global search lists the page and g t opens it", async () => {
  const t = testFormatMessage();
  expect(matchPracticePages(t, PRACTICE, "tasks").map((p) => p.href)).toEqual([
    `/p/${PRACTICE}/tasks`,
  ]);
  expect(matchPracticePages(t, PRACTICE, "tâches").map((p) => p.id)).toEqual(["practice-tasks"]);
  const user = userEvent.setup();
  render(
    <IntlWrapper>
      <GoToOrganisationSlot practice={PRACTICE} />
    </IntlWrapper>,
  );
  await user.keyboard("gt");
  expect(push).toHaveBeenCalledWith(`/p/${PRACTICE}/tasks`);
});
