// Y-01-T37: feature entitlements on screens — import from "@/entitlements".
export {
  CORE,
  decideEntitlement,
  isWrite,
  productOf,
  type DecideInput,
  type EntitlementDecision,
  type Entitlements,
  type EntitlementState,
  type GatedRecord,
} from "./decide";
export { clearGated, gatedStore, recordGatedError, useGatedState, type GatedState } from "./store";
export {
  ENTITLEMENTS_KEY,
  EntitlementsProvider,
  entitlementsKey,
  fetchEntitlements,
  useEntitlement,
  useEntitlements,
  useReportGated,
} from "./useEntitlement";
export {
  NORMAL_ORG_STATE,
  orgStateOf,
  useOrgState,
  type OrgState,
  type OrgStateKind,
  type ReadOnlyReason,
} from "./orgState";
export { useWriteGuard, type WriteBlock, type WriteGuard } from "./useWriteGuard";
