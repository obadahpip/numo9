"use client";

/** Labels of the adjustment states, journal types and books (K-10-T07). */
import { useFormatMessage } from "@/i18n";

import type { AdjustmentBook, AdjustmentState, AdjustmentType } from "./api";
import { adj } from "./messages";

export function useLabels() {
  const fm = useFormatMessage();
  return {
    state: (state: AdjustmentState): string =>
      ({
        draft: fm(adj.stateDraft),
        awaiting_approval: fm(adj.stateAwaiting),
        posted: fm(adj.statePosted),
        discarded: fm(adj.stateDiscarded),
      })[state],
    type: (type: AdjustmentType): string =>
      ({
        adjusting: fm(adj.typeAdjusting),
        reclass: fm(adj.typeReclass),
        tax_adjustment: fm(adj.typeTaxAdjustment),
      })[type],
    book: (book: AdjustmentBook): string =>
      ({
        both: fm(adj.bookBoth),
        accounting: fm(adj.bookAccountingOnly),
        tax: fm(adj.bookTaxOnly),
      })[book],
  };
}
