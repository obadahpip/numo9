import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import {
  ActivityTimeline,
  DescriptionList,
  FormSection,
  KeyFigures,
  ListPage,
  PageHeader,
  PageSection,
  RecordPage,
  ReportWorkspace,
  SegmentedControl,
  SettingsLayout,
  Stepper,
  WizardPage,
} from ".";

describe("PageHeader (Z-02-T03)", () => {
  it("renders the title as the page's h1 with status, description, actions and back link", () => {
    render(
      <PageHeader
        title="Invoice INV-1042"
        status={<span>Awaiting payment</span>}
        description="Sent to Maple Leaf Supply Ltd."
        back={{ label: "Invoices", href: "/o/acme/sales/invoices" }}
        actions={<button type="button">Duplicate</button>}
        primaryAction={<button type="button">Record payment</button>}
      />,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Invoice INV-1042" })).toBeInTheDocument();
    expect(screen.getByText("Awaiting payment")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Invoices/ })).toHaveAttribute(
      "href",
      "/o/acme/sales/invoices",
    );
    const actions = document.querySelector("[data-page-actions]")!;
    // Secondary actions come first, the primary action last (reading order = visual order).
    expect(
      within(actions as HTMLElement)
        .getAllByRole("button")
        .map((b) => b.textContent),
    ).toEqual(["Duplicate", "Record payment"]);
  });

  it("omits empty regions", () => {
    render(<PageHeader title="Journals" />);
    expect(document.querySelector("[data-page-actions]")).toBeNull();
    expect(document.querySelector("[data-page-back]")).toBeNull();
  });
});

describe("PageSection", () => {
  it("labels the section by its heading and draws a panel only when asked", () => {
    const { rerender } = render(
      <PageSection id="lines" title="Lines">
        <p>content</p>
      </PageSection>,
    );
    const region = screen.getByRole("region", { name: "Lines" });
    expect(region).toHaveAttribute("data-variant", "plain");
    rerender(
      <PageSection id="lines" title="Lines" variant="panel" level={3}>
        <p>content</p>
      </PageSection>,
    );
    expect(screen.getByRole("heading", { level: 3, name: "Lines" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Lines" })).toHaveAttribute("data-variant", "panel");
  });
});

describe("record parts", () => {
  it("shows key figures as a labelled description list with tabular values", () => {
    render(
      <KeyFigures
        label="Invoice amounts"
        figures={[
          { id: "total", label: "Total", value: "$4,250.00" },
          {
            id: "due",
            label: "Balance due",
            value: "$1,180.75",
            hint: "Overdue by 3 days",
            tone: "attention",
          },
        ]}
      />,
    );
    const list = screen.getByLabelText("Invoice amounts");
    expect(within(list).getByText("Balance due")).toBeInTheDocument();
    const due = within(list).getByText("$1,180.75");
    expect(due).toHaveClass("figure");
    expect(due.className).toContain("before:bg-[var(--n9-border-danger)]");
    // The meaning is also in words, not only in colour.
    expect(within(list).getByText("Overdue by 3 days")).toBeInTheDocument();
  });

  it("never leaves a description value blank", () => {
    render(
      <DescriptionList
        emptyValue="Not set"
        items={[
          { id: "ref", label: "Reference", value: "" },
          { id: "terms", label: "Terms", value: "Net 30" },
        ]}
      />,
    );
    expect(screen.getByText("Not set")).toBeInTheDocument();
    expect(screen.getByText("Net 30")).toBeInTheDocument();
  });

  it("lists activity with machine-readable times, and an empty message", () => {
    const { rerender } = render(
      <ActivityTimeline
        label="Activity"
        events={[
          {
            id: "1",
            title: "Revision 101-1 created",
            at: "2026-12-21T10:42:00-05:00",
            atLabel: "21 Dec 2026, 10:42",
            tone: "important",
          },
        ]}
      />,
    );
    const list = screen.getByRole("list", { name: "Activity" });
    expect(within(list).getByText("21 Dec 2026, 10:42")).toHaveAttribute(
      "datetime",
      "2026-12-21T10:42:00-05:00",
    );
    rerender(<ActivityTimeline label="Activity" events={[]} empty="No activity yet" />);
    expect(screen.getByText("No activity yet")).toBeInTheDocument();
  });
});

describe("layouts", () => {
  it("list page: the bulk bar replaces the toolbar while rows are selected", () => {
    const { rerender } = render(
      <ListPage header={<PageHeader title="Bills" />} toolbar={<span>Filters</span>}>
        <table />
      </ListPage>,
    );
    expect(document.querySelector("[data-list-toolbar]")).toHaveAttribute(
      "data-list-toolbar",
      "filters",
    );
    rerender(
      <ListPage
        header={<PageHeader title="Bills" />}
        toolbar={<span>Filters</span>}
        bulkBar={<span>3 selected</span>}
      >
        <table />
      </ListPage>,
    );
    expect(screen.queryByText("Filters")).toBeNull();
    expect(screen.getByText("3 selected")).toBeInTheDocument();
  });

  it("record page: the side column is a named complementary region", () => {
    render(
      <RecordPage
        header={<PageHeader title="INV-1042" />}
        aside={<p>Notes</p>}
        asideLabel="Record details"
      >
        <p>Lines</p>
      </RecordPage>,
    );
    expect(screen.getByRole("complementary", { name: "Record details" })).toHaveTextContent(
      "Notes",
    );
  });

  it("form section: a labelled group of fields", () => {
    render(
      <FormSection title="Payment terms" description="Used on every new invoice.">
        <label>
          Days <input />
        </label>
      </FormSection>,
    );
    expect(screen.getByRole("region", { name: "Payment terms" })).toBeInTheDocument();
  });

  it("report workspace: keeps the book notice above the report", () => {
    render(
      <ReportWorkspace header={<PageHeader title="Balance sheet" />} bookNotice="Tax book">
        <table aria-label="Balance sheet" />
      </ReportWorkspace>,
    );
    const notice = document.querySelector("[data-report-book]")!;
    expect(notice).toHaveAttribute("data-report-book", "accounting");
    const table = screen.getByRole("table", { name: "Balance sheet" });
    expect(notice).toHaveTextContent("Tax book");
    expect(notice.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("settings layout: marks the current section", () => {
    render(
      <SettingsLayout
        navLabel="Settings"
        header={<PageHeader title="Lock dates" />}
        groups={[
          {
            id: "org",
            label: "Organisation",
            items: [
              { id: "general", label: "General", href: "/s/general" },
              { id: "lock", label: "Lock dates", href: "/s/lock", current: true },
            ],
          },
        ]}
      >
        <p>form</p>
      </SettingsLayout>,
    );
    const nav = screen.getByRole("navigation", { name: "Settings" });
    // Wide (grouped) and narrow (row) navigation are both in the DOM; CSS shows one.
    for (const link of within(nav).getAllByRole("link", { name: "Lock dates" })) {
      expect(link).toHaveAttribute("aria-current", "page");
    }
  });
});

describe("SegmentedControl (tap pill glide)", () => {
  function Book() {
    const [value, setValue] = useState<"accounting" | "tax" | "compare">("accounting");
    return (
      <SegmentedControl
        label="Book"
        value={value}
        onChange={setValue}
        options={[
          { value: "accounting", label: "Accounting book" },
          { value: "tax", label: "Tax book" },
          { value: "compare", label: "Side by side" },
        ]}
      />
    );
  }

  it("is a radio group with one tab stop and arrow-key selection", async () => {
    const user = userEvent.setup();
    render(<Book />);
    const group = screen.getByRole("radiogroup", { name: "Book" });
    const [accounting, tax, compare] = within(group).getAllByRole("radio");
    expect(accounting).toHaveAttribute("aria-checked", "true");
    expect(tax).toHaveAttribute("tabindex", "-1");
    await user.click(tax!);
    expect(tax).toHaveAttribute("aria-checked", "true");
    await user.keyboard("{ArrowRight}");
    expect(compare).toHaveAttribute("aria-checked", "true");
    expect(compare).toHaveFocus();
    await user.keyboard("{ArrowRight}"); // wraps
    expect(accounting).toHaveAttribute("aria-checked", "true");
    await user.keyboard("{End}");
    expect(compare).toHaveAttribute("aria-checked", "true");
  });
});

describe("wizard", () => {
  const steps = [
    { id: "employees", label: "Employees" },
    { id: "hours", label: "Hours" },
    { id: "review", label: "Review" },
  ];
  const labels = { list: "Pay run steps", position: "Step 2 of 3", completed: "completed" };

  it("marks completed, current and upcoming steps; only reachable steps can be opened", async () => {
    const user = userEvent.setup();
    const onStepSelect = vi.fn();
    render(<Stepper steps={steps} current={1} onStepSelect={onStepSelect} labels={labels} />);
    const items = document.querySelectorAll("[data-step]");
    expect([...items].map((item) => item.getAttribute("data-state"))).toEqual([
      "complete",
      "current",
      "upcoming",
    ]);
    expect(items[1]).toHaveAttribute("aria-current", "step");
    await user.click(screen.getByRole("button", { name: /Employees/ }));
    expect(onStepSelect).toHaveBeenCalledWith(0);
    expect(screen.queryByRole("button", { name: /Review/ })).toBeNull();
  });

  it("moves focus to the new step's heading and keeps the caller's values", async () => {
    const user = userEvent.setup();
    function PayRun() {
      const [step, setStep] = useState(0);
      const [hours, setHours] = useState("");
      return (
        <WizardPage
          steps={steps}
          current={step}
          labels={{ ...labels, position: `Step ${step + 1} of 3` }}
          stepTitle={steps[step]!.label}
          onBack={() => setStep(step - 1)}
          onNext={() => setStep(Math.min(step + 1, 2))}
          footerLabels={{ back: "Back", next: step === 2 ? "Approve pay run" : "Next" }}
        >
          {step === 1 ? (
            <label>
              Hours <input value={hours} onChange={(e) => setHours(e.target.value)} />
            </label>
          ) : (
            <p>step {step}</p>
          )}
        </WizardPage>
      );
    }
    render(<PayRun />);
    expect(screen.queryByRole("button", { name: "Back" })).toBeNull(); // first step
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByRole("heading", { level: 2, name: "Hours" })).toHaveFocus();
    await user.type(screen.getByRole("textbox", { name: "Hours" }), "37.5");
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByRole("button", { name: "Approve pay run" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByRole("textbox", { name: "Hours" })).toHaveValue("37.5");
  });
});
