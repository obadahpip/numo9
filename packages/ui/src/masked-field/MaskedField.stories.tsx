import type { Meta, StoryObj } from "@storybook/react";

import { MaskedField } from "./MaskedField";
import { TEST_SIN, bankLabels, sinLabels } from "./fixtures";

/**
 * MaskedField (M-01-T13): masked by default, Reveal fetches the value (the app confirms the
 * password and audits it), re-masks after 60 seconds; copy is blocked while masked.
 */
const meta: Meta<typeof MaskedField> = { title: "Forms/MaskedField", component: MaskedField };
export default meta;

const reveal = (value: string) => () =>
  new Promise<string | null>((resolve) => setTimeout(() => resolve(value), 400));

export const Masked: StoryObj<typeof MaskedField> = {
  args: { masked: "*** *** 286", labels: sinLabels, onReveal: reveal(TEST_SIN) },
};

export const ShortCountdown: StoryObj<typeof MaskedField> = {
  args: { masked: "*** *** 286", labels: sinLabels, onReveal: reveal(TEST_SIN), seconds: 10 },
};

export const NoPermission: StoryObj<typeof MaskedField> = {
  args: { masked: "*** *** 286", labels: sinLabels, canReveal: false },
};

export const Empty: StoryObj<typeof MaskedField> = {
  args: { masked: "", labels: sinLabels, onAdd: () => undefined },
};

export const WithError: StoryObj<typeof MaskedField> = {
  args: {
    masked: "*** *** 286",
    labels: sinLabels,
    onReveal: () => Promise.resolve(null),
    error: "You don't have permission to see the full SIN.",
  },
};

export const BankAccount: StoryObj<typeof MaskedField> = {
  args: { masked: "•••• 4521", labels: bankLabels, onReveal: reveal("003-12345-0004521") },
};
