import { defineMessages } from "@/i18n";

/** Installation activity and health (W-02-T22). */
export const a = defineMessages({
  title: { id: "numo9Apps.activity.title", defaultMessage: "Activity", description: "Heading" },
  health: { id: "numo9Apps.activity.health", defaultMessage: "Health", description: "Label" },
  healthy: {
    id: "numo9Apps.activity.healthy",
    defaultMessage: "Healthy",
    description: "Health state",
  },
  failing: {
    id: "numo9Apps.activity.failing",
    defaultMessage: "Failing",
    description: "Health state",
  },
  idle: {
    id: "numo9Apps.activity.idle",
    defaultMessage: "No activity yet",
    description: "Health state",
  },
  suspended: {
    id: "numo9Apps.activity.suspended",
    defaultMessage: "Switched off",
    description: "Health state",
  },
  lastCall: {
    id: "numo9Apps.activity.lastCall",
    defaultMessage: "Last call {date}",
    description: "Under the health badge",
  },
  calls: { id: "numo9Apps.activity.calls", defaultMessage: "API calls", description: "Heading" },
  deliveries: {
    id: "numo9Apps.activity.deliveries",
    defaultMessage: "Webhook deliveries",
    description: "Heading",
  },
  noCalls: {
    id: "numo9Apps.activity.noCalls",
    defaultMessage: "The app hasn't called Numo9 yet.",
    description: "Empty table",
  },
  noDeliveries: {
    id: "numo9Apps.activity.noDeliveries",
    defaultMessage: "No webhook deliveries yet.",
    description: "Empty table",
  },
  when: { id: "numo9Apps.activity.when", defaultMessage: "When", description: "Column" },
  request: { id: "numo9Apps.activity.request", defaultMessage: "Request", description: "Column" },
  status: { id: "numo9Apps.activity.status", defaultMessage: "Status", description: "Column" },
  time: { id: "numo9Apps.activity.time", defaultMessage: "Time (ms)", description: "Column" },
  event: { id: "numo9Apps.activity.event", defaultMessage: "Event", description: "Column" },
  attempt: { id: "numo9Apps.activity.attempt", defaultMessage: "Attempt", description: "Column" },
  result: { id: "numo9Apps.activity.result", defaultMessage: "Result", description: "Column" },
  delivered: {
    id: "numo9Apps.activity.delivered",
    defaultMessage: "Delivered",
    description: "Delivery status",
  },
  deliveryFailed: {
    id: "numo9Apps.activity.deliveryFailed",
    defaultMessage: "Failed",
    description: "Delivery status",
  },
  scheduled: {
    id: "numo9Apps.activity.scheduled",
    defaultMessage: "Scheduled",
    description: "Delivery status",
  },
  abandoned: {
    id: "numo9Apps.activity.abandoned",
    defaultMessage: "Not sent",
    description: "Delivery status",
  },
  loadFailed: {
    id: "numo9Apps.activity.loadFailed",
    defaultMessage: "The activity couldn't be loaded.",
    description: "Error",
  },
});
