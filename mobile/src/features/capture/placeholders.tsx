// Y-01-T20: placeholders for the capture feature — the feature agent replaces each export with
// the real screen (same name, same file or a new one re-exported here); the routes in app/
// import from "@/features/capture" and need no change.
import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

/** Y-02-T28 capture hub. */
export function CaptureTab() {
  return <PlaceholderScreen screen="capture" icon="camera" />;
}

/** Y-02-T34 capture review (route /captures/[id]). */
export function CaptureReviewScreen() {
  return <PlaceholderScreen screen="captureReview" icon="document" />;
}
