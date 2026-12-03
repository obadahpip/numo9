import { defineMessages } from "@/i18n";

/** Sheets workspace (L-01): formula bar, grid, tabs, status bar, autosave, list. */
export const sm = defineMessages({
  nameBox: {
    id: "sheets.formulaBar.nameBox",
    defaultMessage: "Cell",
    description: "Label of the name box showing the active cell (B3) or range (B3:D9)",
  },
  formula: {
    id: "sheets.formulaBar.formula",
    defaultMessage: "Formula",
    description: "Label of the formula bar input",
  },
  functions: {
    id: "sheets.formulaBar.functions",
    defaultMessage: "Functions",
    description: "Label of the function suggestions list",
  },
  suggestionsHelp: {
    id: "sheets.formulaBar.suggestionsHelp",
    defaultMessage: "↑ ↓ choose · Tab or Enter insert · Esc close",
    description: "Keyboard help under the function suggestions",
  },
  argumentHint: {
    id: "sheets.formulaBar.argumentHint",
    defaultMessage: "{name} — {about}",
    description: "The current argument and its explanation, e.g. 'col — which column…'",
  },
});
