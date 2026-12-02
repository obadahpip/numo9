import { defineMessages } from "@/i18n";

/** The dashboard tile "Top 5 items by margin" (H-09-T11, wireframe H-09.3 markers 6–7). */
export const awm = defineMessages({
  widgetEmpty: {
    id: "inventory.analyticsWidget.empty",
    defaultMessage: "No sales with a cost this month yet. Margin {amount} · 0 items.",
    description: "Dashboard widget 0 state",
  },
  widgetRow: {
    id: "inventory.analyticsWidget.row",
    defaultMessage: "{rank}. {code} {name}",
    description: "Dashboard widget row: rank, code and name",
  },
  widgetList: {
    id: "inventory.analyticsWidget.list",
    defaultMessage: "Top items by margin",
    description: "Accessible name of the widget's list",
  },
  widgetOpen: {
    id: "inventory.analyticsWidget.open",
    defaultMessage: "View best sellers",
    description: "Dashboard widget link",
  },
  widgetMargin: {
    id: "inventory.analyticsWidget.margin",
    defaultMessage: "{margin} · {pct}",
    description: "Dashboard widget row: margin $ and margin %",
  },
  widgetPercent: {
    id: "inventory.analyticsWidget.percent",
    defaultMessage: "{value} %",
    description: "A margin percentage",
  },
  widgetTotal: {
    id: "inventory.analyticsWidget.total",
    defaultMessage: "Margin this month {amount} · {count, plural, one {# item} other {# items}}",
    description: "Dashboard widget footer: total margin and items ranked",
  },
});
