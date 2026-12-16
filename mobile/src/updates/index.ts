// Y-04-T18: over-the-air updates (ADR-0025) — import from "@/updates".
export {
  READY_SNACKBAR_MS,
  UpdateRuntime,
  expoUpdatesApi,
  type UpdateRuntimeProps,
} from "./UpdateRuntime";
export {
  MIN_CHECK_INTERVAL_MS,
  createUpdateChecker,
  type CheckOutcome,
  type UpdateChecker,
  type UpdatesApi,
} from "./updateCheck";
