import type { Meta, StoryObj } from "@storybook/react";

import { StatusBadge, type StatusKey } from "./StatusBadge";

/**
 * Loan statuses (FN-01-T13): one story per state of the loans list and loan header. The tone
 * comes from the shared status map; the text is always shown (never colour alone). Labels are
 * the en-CA texts of `finance.loan.status`; the app passes the translated ones.
 */
const meta: Meta<typeof StatusBadge> = {
  title: "Finance/Loan status",
  component: StatusBadge,
};
export default meta;
type Story = StoryObj<typeof StatusBadge>;

const story = (status: StatusKey, label: string): Story => ({ args: { status, label } });

export const Draft = story("draft", "Draft");
export const Active = story("active", "Active");
export const PaidOff = story("paid_off", "Paid off");
export const Refinanced = story("refinanced", "Refinanced");
export const WrittenOff = story("written_off", "Written off");

export const AllStates: Story = {
  render: () => (
    <div className="flex flex-wrap gap-2">
      <StatusBadge status="draft" label="Draft" />
      <StatusBadge status="active" label="Active" />
      <StatusBadge status="paid_off" label="Paid off" />
      <StatusBadge status="refinanced" label="Refinanced" />
      <StatusBadge status="written_off" label="Written off" />
    </div>
  ),
};
