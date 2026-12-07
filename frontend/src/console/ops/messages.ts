import { defineMessages } from "@/i18n";

/** Console → Operations › Monitoring (S-04-T12). */
export const m = defineMessages({
  crumb: {
    id: "console.ops.crumb",
    defaultMessage: "Platform console · Operations",
    description: "Breadcrumb of the console's Operations pages",
  },
  sections: {
    id: "console.ops.sections",
    defaultMessage: "Operations",
    description: "Accessible name of the Operations sub-navigation",
  },
  backupsTab: {
    id: "console.ops.backupsTab",
    defaultMessage: "Backups & restores",
    description: "Operations sub-navigation link",
  },
  monitoringTab: {
    id: "console.ops.monitoringTab",
    defaultMessage: "Monitoring",
    description: "Operations sub-navigation link",
  },
  title: {
    id: "console.ops.monitoring.title",
    defaultMessage: "Monitoring",
    description: "Heading of Operations › Monitoring",
  },
  intro: {
    id: "console.ops.monitoring.intro",
    defaultMessage:
      "Production health against the service level objectives, open alerts and recent incidents. Updated {time}.",
    description: "Under the heading; time = when the figures were read",
  },
  prometheusDown: {
    id: "console.ops.monitoring.prometheusDown",
    defaultMessage:
      "The metrics server can't be reached, so the status tiles are unknown. Alerts and incidents below are still current.",
    description: "Notice when Prometheus is unreachable",
  },
  prometheusOff: {
    id: "console.ops.monitoring.prometheusOff",
    defaultMessage:
      "The metrics server isn't configured in this environment, so the status tiles are unknown.",
    description: "Notice when NUMO9_PROMETHEUS_URL is empty",
  },
  statusHeading: {
    id: "console.ops.monitoring.statusHeading",
    defaultMessage: "Service level objectives",
    description: "Section heading of the status tiles",
  },
  availability: {
    id: "console.ops.monitoring.tile.availability",
    defaultMessage: "Availability (30 days)",
    description: "Status tile",
  },
  error_rate: {
    id: "console.ops.monitoring.tile.errorRate",
    defaultMessage: "Error rate",
    description: "Status tile",
  },
  api_p95: {
    id: "console.ops.monitoring.tile.apiP95",
    defaultMessage: "API response time (p95)",
    description: "Status tile",
  },
  report_p95: {
    id: "console.ops.monitoring.tile.reportP95",
    defaultMessage: "Report runs (p95)",
    description: "Status tile",
  },
  dashboard_p95: {
    id: "console.ops.monitoring.tile.dashboardP95",
    defaultMessage: "Dashboards (p95)",
    description: "Status tile",
  },
  queue_lag: {
    id: "console.ops.monitoring.tile.queueLag",
    defaultMessage: "Oldest waiting job",
    description: "Status tile",
  },
  targetHigher: {
    id: "console.ops.monitoring.targetHigher",
    defaultMessage: "Target at least {target}",
    description: "Under a tile whose value must stay above the target",
  },
  targetLower: {
    id: "console.ops.monitoring.targetLower",
    defaultMessage: "Target under {target}",
    description: "Under a tile whose value must stay below the target",
  },
  stateOk: {
    id: "console.ops.monitoring.state.ok",
    defaultMessage: "On target",
    description: "Tile state",
  },
  stateBreach: {
    id: "console.ops.monitoring.state.breach",
    defaultMessage: "Off target",
    description: "Tile state",
  },
  stateUnknown: {
    id: "console.ops.monitoring.state.unknown",
    defaultMessage: "Unknown",
    description: "Tile state",
  },
  seconds: {
    id: "console.ops.monitoring.seconds",
    defaultMessage: "{value} s",
    description: "A duration in seconds, e.g. 0.42 s",
  },
  alertsHeading: {
    id: "console.ops.monitoring.alertsHeading",
    defaultMessage: "Open alerts",
    description: "Section heading",
  },
  noAlerts: {
    id: "console.ops.monitoring.noAlerts",
    defaultMessage: "No alert is firing.",
    description: "Empty open alerts",
  },
  alertLine: {
    id: "console.ops.monitoring.alertLine",
    defaultMessage: "{metric} {threshold} for {duration}",
    description: "What an alert measures: metric, threshold and how long",
  },
  since: {
    id: "console.ops.monitoring.since",
    defaultMessage: "Since {time}",
    description: "When an alert started",
  },
  runbook: {
    id: "console.ops.monitoring.runbook",
    defaultMessage: "Runbook {id}",
    description: "Link to the alert's runbook entry",
  },
  severity_critical: {
    id: "console.ops.monitoring.severity.critical",
    defaultMessage: "Critical",
    description: "Alert severity",
  },
  severity_warning: {
    id: "console.ops.monitoring.severity.warning",
    defaultMessage: "Warning",
    description: "Alert severity",
  },
  severity_info: {
    id: "console.ops.monitoring.severity.info",
    defaultMessage: "Information",
    description: "Alert severity",
  },
  errorsHeading: {
    id: "console.ops.monitoring.errorsHeading",
    defaultMessage: "Top errors (last hour)",
    description: "Section heading: views answering 5xx",
  },
  noErrors: {
    id: "console.ops.monitoring.noErrors",
    defaultMessage: "No server errors in the last hour.",
    description: "Empty top errors",
  },
  view: { id: "console.ops.monitoring.view", defaultMessage: "Endpoint", description: "Column" },
  errors: { id: "console.ops.monitoring.errors", defaultMessage: "Errors", description: "Column" },
  latencyHeading: {
    id: "console.ops.monitoring.latencyHeading",
    defaultMessage: "API response time (p95), last 24 hours",
    description: "Section heading of the latency chart",
  },
  latencyChart: {
    id: "console.ops.monitoring.latencyChart",
    defaultMessage: "API response time p95 every 15 minutes, last 24 hours",
    description: "Accessible name of the latency chart",
  },
  noLatency: {
    id: "console.ops.monitoring.noLatency",
    defaultMessage: "No latency data.",
    description: "Empty latency chart",
  },
  incidentsHeading: {
    id: "console.ops.monitoring.incidentsHeading",
    defaultMessage: "Incidents",
    description: "Section heading: recent alerts, open and resolved",
  },
  noIncidents: {
    id: "console.ops.monitoring.noIncidents",
    defaultMessage: "No incident recorded yet.",
    description: "Empty incidents",
  },
  alert: { id: "console.ops.monitoring.alert", defaultMessage: "Alert", description: "Column" },
  status: { id: "console.ops.monitoring.status", defaultMessage: "Status", description: "Column" },
  started: {
    id: "console.ops.monitoring.started",
    defaultMessage: "Started",
    description: "Column",
  },
  ended: { id: "console.ops.monitoring.ended", defaultMessage: "Ended", description: "Column" },
  firing: {
    id: "console.ops.monitoring.firing",
    defaultMessage: "Firing",
    description: "Incident status",
  },
  resolved: {
    id: "console.ops.monitoring.resolved",
    defaultMessage: "Resolved",
    description: "Incident status",
  },
  loading: {
    id: "console.ops.monitoring.loading",
    defaultMessage: "Reading production status…",
    description: "While the page loads",
  },
  loadFailed: {
    id: "console.ops.monitoring.loadFailed",
    defaultMessage: "We couldn't load the production status",
    description: "Error state",
  },
  none: {
    id: "console.ops.monitoring.none",
    defaultMessage: "—",
    description: "No value (unknown figure, incident not ended)",
  },
  alertTitle: {
    id: "console.ops.monitoring.alertTitle",
    defaultMessage: "{severity} · {summary}",
    description: "Open alert heading: severity, then what is wrong",
  },
  retry: { id: "console.ops.monitoring.retry", defaultMessage: "Try again", description: "Button" },
});
