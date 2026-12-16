// Y-01-T20: placeholders for the requests feature — the feature agent replaces each export with
// the real screen (same name, same file or a new one re-exported here); the routes in app/
// import from "@/features/requests" and need no change.
import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

/** Y-03 leave and expense claims. */
export function RequestsTab() {
  return <PlaceholderScreen screen="requests" icon="inbox" />;
}

/** Y-03 leave request detail (route /leave/[id]). */
export function LeaveRequestDetailScreen() {
  return <PlaceholderScreen screen="leaveRequest" icon="calendar" />;
}
