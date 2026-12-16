// Y-01-T20: placeholders for the time feature — the feature agent replaces each export with
// the real screen (same name, same file or a new one re-exported here); the routes in app/
// import from "@/features/time" and need no change.
import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

/** Y-03 timesheets and timer. */
export function TimeTab() {
  return <PlaceholderScreen screen="time" icon="clock" />;
}
