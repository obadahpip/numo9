import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { invoice } from "@/sales/invoices/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { BillableItemsDrawer } from "./BillableItemsDrawer";
import { INVOICE, ITEMS, ORG, list, planByTask } from "./fixtures";

/**
 * J-03-T08 — the billable items picker: grouped by project › task (or Expenses), select all, a
 * USD expense listed but not addable, grouping and mark-up sent to the server's dry run, and the
 * running total equal to the lines added.
 */
interface Sent {
  url: string;
  method: string;
  body: Record<string, unknown> | null;
}

function serve(conflict = false) {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
        sent.push({ url, method, body });
        if (method === "GET") return { body: list() };
        const keys = (body?.items as string[]) ?? [];
        const lines = planByTask(keys, Number(body?.markup_pct ?? 0));
        const total = lines.reduce((n, l) => n + Number(l.amount), 0).toFixed(2);
        if (body?.dry_run) return { body: { lines, total } };
        if (conflict) {
          return {
            status: 409,
            body: {
              code: "billable.already_billed",
              detail: "Already billed",
              params: { items: keys },
            },
          };
        }
        const added = lines.map((line, n) => ({
          ...invoice().lines[0]!,
          id: `added-${n}`,
          description: line.description,
          net: line.amount,
          billable_key: `key-${n}`,
        }));
        return { status: 201, body: { lines, total, invoice: invoice({ lines: added }) } };
      }),
    ),
  );
  return sent;
}

describe("BillableItemsDrawer (J-03-T08)", () => {
  it("adds lines whose total equals the running total", async () => {
    const sent = serve();
    const onAdded = vi.fn();
    const onOpenChange = vi.fn();
    renderWithIntl(
      <BillableItemsDrawer
        org={ORG}
        invoiceId={INVOICE}
        open
        onOpenChange={onOpenChange}
        onAdded={onAdded}
        delay={0}
      />,
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Add billable items — Birchwood Homes",
    });
    // grouped: the project, its tasks and its expenses
    const project = within(dialog).getByRole("region", { name: "RENO-24 Kitchen renovation" });
    expect(within(project).getByText("Demolition")).toBeInTheDocument();
    expect(within(project).getByText("Cabinet install")).toBeInTheDocument();
    expect(within(project).getByText("Expenses")).toBeInTheDocument();
    // the USD expense is listed with its reason and can't be chosen
    expect(within(dialog).getByText(/In USD: it can't go on a CAD invoice/)).toBeInTheDocument();
    const usd = within(dialog).getByRole("checkbox", { name: /Cascade Tools/ });
    expect(usd).toBeDisabled();

    await userEvent.click(within(dialog).getByRole("checkbox", { name: "Select all (4)" }));
    await userEvent.click(within(dialog).getByRole("radio", { name: "One line per task" }));
    const markup = within(dialog).getByRole("textbox", { name: "Mark-up on expenses (%)" });
    await userEvent.clear(markup);
    await userEvent.type(markup, "10");
    const total = within(dialog).getByText(/Running total/);
    await waitFor(() => expect(total).toHaveTextContent("Running total $1,561.70 (before tax)"));
    expect(within(dialog).getByText("4 items · 13:30 h · 3 lines")).toBeInTheDocument();
    const dry = sent.filter((s) => s.method === "POST").at(-1)!;
    expect(dry.body).toMatchObject({ grouping: "task", markup_pct: "10", dry_run: true });
    expect((dry.body?.items as string[]).sort()).toEqual(
      ITEMS.filter((i) => i.addable)
        .map((i) => i.key)
        .sort(),
    );

    await userEvent.click(within(dialog).getByRole("button", { name: "Add 3 lines" }));
    await waitFor(() => expect(onAdded).toHaveBeenCalledTimes(1));
    const [saved, count] = onAdded.mock.calls[0]!;
    expect(count).toBe(3);
    const addedTotal = (saved.lines as { net: string }[]).reduce((n, l) => n + Number(l.net), 0);
    expect(addedTotal.toFixed(2)).toBe("1561.70"); // running total = lines added
    const add = sent.filter((s) => s.method === "POST").at(-1)!;
    expect(add.body?.dry_run).toBeUndefined();
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("selects a project's items and is accessible", async () => {
    serve();
    renderWithIntl(
      <BillableItemsDrawer
        org={ORG}
        invoiceId={INVOICE}
        open
        onOpenChange={() => undefined}
        onAdded={() => undefined}
        delay={0}
      />,
    );
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "Select all of RENO-24" }));
    await waitFor(() =>
      expect(within(dialog).getByText(/Running total/)).toHaveTextContent("$1,544.50"),
    );
    await expectNoAxeViolations(document.body);
  });

  it("reloads the list when someone billed an item first", async () => {
    const sent = serve(true);
    const onAdded = vi.fn();
    renderWithIntl(
      <BillableItemsDrawer
        org={ORG}
        invoiceId={INVOICE}
        open
        onOpenChange={() => undefined}
        onAdded={onAdded}
        delay={0}
      />,
    );
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "Select all (4)" }));
    const add = await within(dialog).findByRole("button", { name: /Add 3 lines/ });
    await waitFor(() => expect(add).toBeEnabled());
    await userEvent.click(add);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Some of these items were just billed on another invoice.",
    );
    expect(onAdded).not.toHaveBeenCalled();
    expect(sent.filter((s) => s.method === "GET")).toHaveLength(2);
  });
});
