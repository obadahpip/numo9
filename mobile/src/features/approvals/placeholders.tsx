// Y-01-T20: placeholders for the approvals feature — the feature agent replaces each export with
// the real screen (same name, same file or a new one re-exported here); the routes in app/
// import from "@/features/approvals" and need no change.
import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

/** Y-02-T24…T27 approvals. */
export function ApprovalsTab() {
  return <PlaceholderScreen screen="approvals" icon="approvals" />;
}

/** Y-02 bill detail & approve (route /bills/[id]). */
export function BillDetailScreen() {
  return <PlaceholderScreen screen="bill" icon="document" />;
}

/** Y-02-T27 expense-claim approval (route /expense-claims/[id]). */
export function ExpenseClaimDetailScreen() {
  return <PlaceholderScreen screen="expenseClaim" icon="document" />;
}
