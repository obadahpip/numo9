import { defineMessages } from "@/i18n";

/** The dashboard widget "Management KPIs" (H-13-T10, wireframe H-13.4 markers 4–6). */
export const kwm = defineMessages({
  list: {
    id: "kpis.widget.list",
    defaultMessage: "Management KPIs",
    description: "Accessible name of the widget's list of KPIs",
  },
  open: {
    id: "kpis.widget.open",
    defaultMessage: "Open Management KPIs",
    description: "Link from the widget to the KPI dashboard",
  },
  empty: {
    id: "kpis.widget.empty",
    defaultMessage: "No KPIs to show. Choose KPIs in the widget settings.",
    description: "The widget without KPIs",
  },
  status: {
    id: "kpis.widget.status",
    defaultMessage: "{status, select, on_target {On target} watch {Watch} alert {Alert} other {}}",
    description: "Threshold status chip in the widget",
  },
});
