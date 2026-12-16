// Y-01-T20: placeholders for the notifications feature — the feature agent replaces each export with
// the real screen (same name, same file or a new one re-exported here); the routes in app/
// import from "@/features/notifications" and need no change.
import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

/** Y-02-T42 notifications centre (route /notifications). */
export function NotificationsScreen() {
  return <PlaceholderScreen screen="notifications" icon="bell" />;
}
