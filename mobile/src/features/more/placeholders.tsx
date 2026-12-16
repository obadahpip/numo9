// Y-01-T20: placeholders for the more feature — the feature agent replaces each export with
// the real screen (same name, same file or a new one re-exported here); the routes in app/
// import from "@/features/more" and need no change.
import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

/** Y-02 More: banking, taxes, documents, settings…. */
export function MoreTab() {
  return <PlaceholderScreen screen="more" icon="more" />;
}

/** Y-02 tax payment status (route /tax-payments/[id]). */
export function TaxPaymentDetailScreen() {
  return <PlaceholderScreen screen="taxPayment" icon="document" />;
}
