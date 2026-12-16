// Y-01-T32: error boundary and refusal screens — import from "@/errors".
export {
  AppErrorBoundary,
  CrashScreen,
  RouteErrorBoundary,
  type AppErrorBoundaryProps,
  type CrashScreenProps,
} from "./AppErrorBoundary";
export {
  isUnexpectedError,
  QueryErrorView,
  renderApiError,
  type ApiErrorViewOptions,
  type QueryErrorViewProps,
} from "./QueryErrorView";
export {
  GatedScreen,
  NotFoundScreen,
  packagesWebUrl,
  PermissionScreen,
  RouteNotFoundScreen,
  type GatedScreenProps,
  type NotFoundScreenProps,
  type PermissionScreenProps,
} from "./screens";
