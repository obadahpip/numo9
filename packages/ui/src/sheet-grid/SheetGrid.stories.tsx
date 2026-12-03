import type { Meta, StoryObj } from "@storybook/react";

import { DemoSheet } from "./fixtures";
import { SheetGrid } from "./SheetGrid";

/** SheetGrid (L-01-T06): the Sheets grid — virtualised, Excel keyboard, frozen panes. */
const meta: Meta<typeof SheetGrid> = {
  title: "Data/SheetGrid",
  component: SheetGrid,
};
export default meta;
type Story = StoryObj<typeof SheetGrid>;

/** The L-01 performance target: 200 rows × 50 columns (e2e/sheet-grid.spec.ts measures fps). */
export const TwoHundredByFifty: Story = {
  render: () => <DemoSheet rows={200} cols={50} height={760} />,
  // The a11y panel's axe run would compete with the measurement; axe covers the Small story.
  parameters: { a11y: { disable: true } },
};

/** Row 1 and column A frozen. */
export const FrozenPanes: Story = {
  render: () => <DemoSheet rows={200} cols={50} frozenRows={1} frozenCols={1} height={480} />,
};

export const Small: Story = {
  render: () => <DemoSheet rows={12} cols={6} height={360} />,
};

export const ReadOnly: Story = {
  render: () => <DemoSheet rows={12} cols={6} height={360} readOnly />,
};
