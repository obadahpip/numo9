// Y-01-T20: placeholders for the pay feature — the feature agent replaces each export with
// the real screen (same name, same file or a new one re-exported here); the routes in app/
// import from "@/features/pay" and need no change.
import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

/** Y-03 pay stubs and slips. */
export function PayTab() {
  return <PlaceholderScreen screen="pay" icon="wallet" />;
}

/** Y-03 pay stub detail (route /pay-stubs/[id]). */
export function PayStubDetailScreen() {
  return <PlaceholderScreen screen="payStub" icon="document" />;
}

/** Y-03 T4/T4A slip (route /slips/[id]). */
export function SlipDetailScreen() {
  return <PlaceholderScreen screen="slip" icon="document" />;
}
