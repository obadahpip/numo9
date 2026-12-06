import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { pseudoCatalog } from "@/i18n/pseudo";
import { IntlWrapper, testMessages } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import enCA from "../../../messages/en-CA.json";
import frCA from "../../../messages/fr-CA.json";
import type { Checklist } from "./api";
import { ChecklistPanel } from "./ChecklistPanel";
import { CHECKLIST, checklist, ORG, td1Answer, td1Claim, WORKER_ID } from "./fixtures";
import { TD1Helper } from "./TD1Helper";

/**
 * M-04-T13 — i18n + a11y of the onboarding screens (the checklist M-04-T11 and the TD1 helper
 * M-04-T12; the offboarding wizard M-04-T09 is not built yet): axe finds no violation in English,
 * Canadian French and the +30 % pseudo-locale; every people.onboarding.* message exists in both
 * catalogues and is translated; keyboard-only — Tab reaches a task's Complete… button, the dialog
 * takes the focus, its note and confirm are reachable, Escape closes it and the focus returns;
 * progress is never conveyed by the bar alone (named bar + live sentence), statuses are words,
 * every TD1 field has a label and its guidance as description, the total and claim code sit in a
 * polite live region.
 */
afterEach(() => vi.unstubAllGlobals());

type Tree = { [key: string]: string | Tree };

function flat(tree: Tree, prefix = ""): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((all, [key, value]) => {
    const id = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" ? { ...all, [id]: value } : { ...all, ...flat(value, id) };
  }, {});
}

function serve(current: Checklist = checklist()) {
  let state = current;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.includes("/people/checklists?")) return { body: { results: [state] } };
        if (url.includes(`/checklists/${CHECKLIST}/items/`) && init?.method === "POST") {
          const code = url.split("/items/")[1];
          state = checklist({
            items: state.items.map((i) =>
              i.code === code ? { ...i, status: "done", overdue: false } : i,
            ),
          });
          return { body: state };
        }
        if (url.endsWith(`/checklists/${CHECKLIST}`)) return { body: state };
        if (url.includes("/people/td1?"))
          return {
            body: (() => {
              const answer = td1Answer({ claims: [td1Claim()], missing: ["TD1ON"] });
              answer.forms[0]!.on_file = true;
              return answer;
            })(),
          };
        if (url.endsWith("/people/td1/preview"))
          return {
            body: { code: "1", tc: "16452.00", from_table: true, edition: "x", reason: "" },
          };
        return { status: 404, body: {} };
      }),
    ),
  );
}

const LOCALES: [string, string, Record<string, unknown>][] = [
  ["English", "en-CA", enCA],
  ["French", "fr-CA", frCA],
  ["pseudo-locale (+30 %)", "en-CA", pseudoCatalog(testMessages)],
];

describe.each(LOCALES)("onboarding screens in %s", (_name, locale, messages) => {
  it("have no axe violations", async () => {
    serve();
    const { container, unmount } = render(
      <IntlWrapper locale={locale} messages={messages}>
        <ChecklistPanel org={ORG} workerId={WORKER_ID} />
      </IntlWrapper>,
    );
    await screen.findByRole("progressbar");
    await expectNoAxeViolations(container);
    unmount();
    const td1 = render(
      <IntlWrapper locale={locale} messages={messages}>
        <TD1Helper org={ORG} workerId={WORKER_ID} year={2026} />
      </IntlWrapper>,
    );
    await screen.findAllByRole("region");
    await expectNoAxeViolations(td1.container);
  });
});

it("translates every onboarding message to Canadian French", () => {
  const en = flat(enCA as Tree);
  const fr = flat(frCA as Tree);
  const keys = Object.keys(en).filter((k) => k.startsWith("people.onboarding."));
  expect(keys.length).toBeGreaterThan(60);
  const same = new Set([
    "people.onboarding.checklist.doneBy",
    "people.onboarding.td1.form",
    "people.onboarding.offboarding.reasonOption",
    "people.onboarding.offboarding.stepItem",
  ]);
  expect(keys.filter((k) => fr[k] === undefined || (fr[k] === en[k] && !same.has(k)))).toEqual([]);
});

it("completes a task with the keyboard alone; the dialog takes and returns the focus", async () => {
  serve();
  const user = userEvent.setup();
  render(
    <IntlWrapper>
      <ChecklistPanel org={ORG} workerId={WORKER_ID} />
    </IntlWrapper>,
  );
  const button = await screen.findByRole("button", {
    name: "Complete “Signed offer letter on file”",
  });
  // Tab from the top until the task's button has the focus
  for (let n = 0; n < 12 && document.activeElement !== button; n += 1) await user.tab();
  expect(button).toHaveFocus();
  await user.keyboard("{Enter}");
  const dialog = await screen.findByRole("dialog", { name: "Complete a task" });
  expect(dialog.contains(document.activeElement)).toBe(true);
  await user.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  await waitFor(() => expect(button).toHaveFocus());
  await user.keyboard("{Enter}");
  const again = await screen.findByRole("dialog", { name: "Complete a task" });
  const note = within(again).getByLabelText("Note (optional)");
  note.focus();
  await user.keyboard("On file");
  await user.tab(); // Cancel
  await user.tab(); // Mark as done
  expect(within(again).getByRole("button", { name: "Mark as done" })).toHaveFocus();
  await user.keyboard("{Enter}");
  await waitFor(() =>
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "50"),
  );
  expect(screen.getByRole("status")).toHaveTextContent("Tasks complete: 2 of 4.");
  // the focus stays on the task: its action is now Reopen
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Reopen “Signed offer letter on file”" }),
    ).toHaveFocus(),
  );
});

it("never conveys progress or status by colour alone and names every field", async () => {
  serve();
  const { unmount } = render(
    <IntlWrapper>
      <ChecklistPanel org={ORG} workerId={WORKER_ID} />
    </IntlWrapper>,
  );
  const bar = await screen.findByRole("progressbar", { name: "Tasks complete: 1 of 4." });
  expect(bar).toHaveAttribute("aria-valuemin", "0");
  expect(screen.getByText("Tasks complete: 1 of 4. (25%)").closest("[aria-live]")).not.toBeNull();
  for (const row of within(screen.getByRole("list", { name: "Tasks" })).getAllByRole("listitem")) {
    expect(row).toHaveAccessibleName(/ — .*, due .*, (Open|Done)/);
    expect(within(row).getByText(/^(✓ Done|○ Open|⚠ Overdue \d+ days?|↷ Skipped)$/)).toBeVisible();
  }
  unmount();

  render(
    <IntlWrapper>
      <TD1Helper org={ORG} workerId={WORKER_ID} year={2026} />
    </IntlWrapper>,
  );
  const federal = await screen.findByRole("region", { name: "TD1 2026" });
  for (const field of within(federal).getAllByRole("textbox")) {
    expect(field).toHaveAccessibleName();
    expect(field).toHaveAccessibleDescription();
  }
  for (const box of within(federal).getAllByRole("checkbox")) {
    expect(box).toHaveAccessibleName();
    expect(box).toHaveAccessibleDescription();
  }
  const total = within(federal)
    .getByText(/Total claim amount/)
    .closest("[aria-live]");
  expect(total).toHaveAttribute("aria-live", "polite");
  await waitFor(() => expect(within(federal).getByText("Claim code 1")).toBeVisible());
  expect(within(federal).getByText("✓ On file")).toBeVisible();
});
