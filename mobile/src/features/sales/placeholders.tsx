// Y-01-T20: placeholders for the sales feature — the feature agent replaces each export with
// the real screen (same name, same file or a new one re-exported here); the routes in app/
// import from "@/features/sales" and need no change.
import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

/** Y-02 invoice detail (route /invoices/[id]). */
export function InvoiceDetailScreen() {
  return <PlaceholderScreen screen="invoice" icon="document" />;
}
