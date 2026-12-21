import type { Meta, StoryObj } from "@storybook/react";
import { useState } from "react";

import { Button } from "../primitives/Button";
import { StatusBadge } from "../primitives/StatusBadge";

import {
  ActivityTimeline,
  DescriptionList,
  FormPage,
  FormSection,
  KeyFigures,
  ListPage,
  PageHeader,
  PageSection,
  RecordPage,
  ReportWorkspace,
  SegmentedControl,
  SettingsLayout,
  WizardPage,
} from ".";

/**
 * Page templates (Z-02-T03): the frame every working page uses inside the AppShell. Sample
 * Canadian data; the tables are stand-ins for DataGrid / ReportTable.
 */
const meta: Meta = { title: "Layout/Page templates", parameters: { layout: "padded" } };
export default meta;
type Story = StoryObj;

const rows = [
  ["INV-1042", "Maple Leaf Supply Ltd.", "31 Dec 2026", "sent", "$4,250.00"],
  ["INV-1041", "Prairie Bakery Inc.", "20 Dec 2026", "overdue", "$1,180.75"],
  ["INV-1040", "Northern Lights Studio", "15 Dec 2026", "paid", "$12,600.00"],
] as const;

const STATUS_LABELS = { sent: "Awaiting payment", overdue: "Overdue", paid: "Paid" } as const;

function SampleTable() {
  return (
    <div className="overflow-x-auto rounded-lg border border-border bg-surface">
      <table className="w-full text-sm">
        <thead className="bg-surface-subtle text-xs text-fg-subtle">
          <tr>
            {["Number", "Customer", "Due", "Status", "Amount"].map((h) => (
              <th
                key={h}
                className={`px-4 py-2 font-medium ${h === "Amount" ? "text-end" : "text-start"}`}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r[0]} className="border-t border-border-subtle">
              <td className="px-4 py-2.5 font-medium">{r[0]}</td>
              <td className="px-4 py-2.5">{r[1]}</td>
              <td className="px-4 py-2.5 tabular-nums">{r[2]}</td>
              <td className="px-4 py-2.5">
                <StatusBadge status={r[3]} label={STATUS_LABELS[r[3]]} />
              </td>
              <td className="px-4 py-2.5 text-end tabular-nums">{r[4]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const List: Story = {
  render: () => (
    <ListPage
      header={
        <PageHeader
          title="Invoices"
          description="Create, send and follow up on customer invoices."
          actions={<Button variant="secondary">Import</Button>}
          primaryAction={<Button variant="primary">New invoice</Button>}
        />
      }
      summary={
        <KeyFigures
          label="Invoice totals"
          figures={[
            { id: "draft", label: "Draft", value: "$2,300.00", hint: "2 invoices" },
            { id: "awaiting", label: "Awaiting payment", value: "$18,040.00", hint: "7 invoices" },
            {
              id: "overdue",
              label: "Overdue",
              value: "$1,180.75",
              hint: "1 invoice",
              tone: "attention",
            },
          ]}
        />
      }
      toolbar={
        <>
          <input
            aria-label="Search invoices"
            placeholder="Search number, customer or amount"
            className="h-9 w-72 max-w-full rounded-md border border-border bg-surface px-3 text-sm"
          />
          <Button variant="secondary" size="sm">
            Filters
          </Button>
        </>
      }
    >
      <SampleTable />
    </ListPage>
  ),
};

export const Record: Story = {
  render: () => (
    <RecordPage
      header={
        <PageHeader
          back={{ label: "Invoices", href: "#" }}
          title="INV-1041"
          status={<StatusBadge status="overdue" label="Overdue" />}
          meta={
            <>
              <span>Prairie Bakery Inc.</span>
              <span>Issued 20 Nov 2026</span>
              <span>Due 20 Dec 2026</span>
            </>
          }
          actions={<Button variant="secondary">Send reminder</Button>}
          primaryAction={<Button variant="primary">Record payment</Button>}
        />
      }
      figures={
        <KeyFigures
          label="Invoice amounts"
          figures={[
            { id: "total", label: "Total", value: "$1,180.75" },
            { id: "paid", label: "Paid", value: "$0.00" },
            {
              id: "due",
              label: "Balance due",
              value: "$1,180.75",
              hint: "Overdue by 1 day",
              tone: "attention",
            },
          ]}
        />
      }
      asideLabel="Record details"
      aside={
        <>
          <PageSection title="Details" variant="panel">
            <DescriptionList
              layout="stacked"
              items={[
                { id: "ref", label: "Reference", value: "PO 7731" },
                { id: "terms", label: "Terms", value: "Net 30" },
                { id: "tax", label: "Tax", value: "GST/HST 13 % (ON)" },
              ]}
            />
          </PageSection>
          <PageSection title="Activity">
            <ActivityTimeline
              label="Activity"
              events={[
                {
                  id: "3",
                  title: "Reminder sent to accounts@prairiebakery.ca",
                  at: "2026-12-21T09:00",
                  atLabel: "21 Dec 2026, 09:00",
                },
                {
                  id: "2",
                  title: "Approved by Dana Lee",
                  at: "2026-11-20T15:10",
                  atLabel: "20 Nov 2026, 15:10",
                  tone: "important",
                },
                {
                  id: "1",
                  title: "Created by Sam Roy",
                  at: "2026-11-20T14:02",
                  atLabel: "20 Nov 2026, 14:02",
                },
              ]}
            />
          </PageSection>
        </>
      }
    >
      <PageSection title="Lines" variant="panel">
        <SampleTable />
      </PageSection>
    </RecordPage>
  ),
};

export const Form: Story = {
  render: () => (
    <FormPage
      header={<PageHeader back={{ label: "Settings", href: "#" }} title="Payment terms" />}
      summaryLabel="What changes"
      summary={
        <PageSection title="What changes" variant="panel" level={3}>
          <p className="text-sm text-fg-muted">
            New invoices use Net 30. Existing invoices keep their terms.
          </p>
        </PageSection>
      }
    >
      <FormSection title="Default terms" description="Proposed on every new invoice and bill.">
        <label className="flex flex-col gap-1 text-sm">
          Invoices
          <input
            defaultValue="Net 30"
            className="h-control-md rounded-md border border-border bg-surface px-3"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Bills
          <input
            defaultValue="Net 45"
            className="h-control-md rounded-md border border-border bg-surface px-3"
          />
        </label>
      </FormSection>
      <FormSection title="Early payment discount" description="Shown on the invoice when set.">
        <label className="flex flex-col gap-1 text-sm">
          Discount (%)
          <input
            inputMode="decimal"
            className="h-control-md w-32 rounded-md border border-border bg-surface px-3"
          />
        </label>
      </FormSection>
    </FormPage>
  ),
};

function ReportDemo() {
  const [book, setBook] = useState("accounting");
  const [period, setPeriod] = useState("month");
  return (
    <ReportWorkspace
      header={
        <PageHeader
          title="Balance sheet"
          meta={<span>As at 30 Nov 2026</span>}
          actions={<Button variant="secondary">Print</Button>}
          primaryAction={<Button variant="secondary">Export</Button>}
        />
      }
      controls={
        <>
          <SegmentedControl
            label="Period"
            value={period}
            onChange={setPeriod}
            options={[
              { value: "month", label: "Month" },
              { value: "quarter", label: "Quarter" },
              { value: "year", label: "Fiscal year" },
            ]}
          />
          <SegmentedControl
            label="Book"
            value={book}
            onChange={setBook}
            options={[
              { value: "accounting", label: "Accounting book" },
              { value: "tax", label: "Tax book" },
              { value: "compare", label: "Side by side" },
            ]}
          />
        </>
      }
      bookNotice={
        book === "tax"
          ? "Tax book"
          : book === "compare"
            ? "Accounting and tax books"
            : "Accounting book"
      }
      footnote="Amounts in CAD. Generated 21 Dec 2026, 10:42."
    >
      <SampleTable />
    </ReportWorkspace>
  );
}

export const Report: Story = { render: () => <ReportDemo /> };

export const Settings: Story = {
  render: () => (
    <SettingsLayout
      navLabel="Settings"
      groups={[
        {
          id: "org",
          label: "Organisation",
          items: [
            { id: "general", label: "General", href: "#" },
            { id: "lock", label: "Lock dates", href: "#", current: true },
            { id: "users", label: "Users and roles", href: "#" },
          ],
        },
        {
          id: "tax",
          label: "Tax",
          items: [
            { id: "reg", label: "Tax registrations", href: "#" },
            { id: "codes", label: "Tax codes", href: "#" },
          ],
        },
      ]}
      header={
        <PageHeader
          title="Lock dates"
          description="No one can post or change transactions on or before these dates."
        />
      }
    >
      <FormSection title="Lock dates">
        <label className="flex flex-col gap-1 text-sm">
          Lock for everyone except advisers
          <input
            type="date"
            defaultValue="2026-09-30"
            className="h-control-md w-48 rounded-md border border-border bg-surface px-3"
          />
        </label>
      </FormSection>
    </SettingsLayout>
  ),
};

function WizardDemo() {
  const steps = [
    { id: "employees", label: "Employees", hint: "Who is paid" },
    { id: "hours", label: "Hours", hint: "Hours and earnings" },
    { id: "deductions", label: "Deductions" },
    { id: "review", label: "Review", hint: "Check and approve" },
  ];
  const [step, setStep] = useState(1);
  return (
    <WizardPage
      steps={steps}
      current={step}
      onStepSelect={setStep}
      labels={{
        list: "Pay run steps",
        position: `Step ${step + 1} of ${steps.length}`,
        completed: "completed",
      }}
      stepTitle={steps[step]!.label}
      stepDescription="Enter the hours worked in the pay period."
      onBack={() => setStep(Math.max(0, step - 1))}
      onNext={() => setStep(Math.min(steps.length - 1, step + 1))}
      footerLabels={{ back: "Back", next: step === steps.length - 1 ? "Approve pay run" : "Next" }}
      footerExtra={<Button variant="ghost">Save draft</Button>}
    >
      <SampleTable />
    </WizardPage>
  );
}

export const Wizard: Story = { render: () => <WizardDemo /> };
