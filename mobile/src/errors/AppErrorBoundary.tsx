/**
 * Y-01-T32: global error boundary. A render crash shows ErrorState ("This screen hit a problem",
 * "Try again" that re-mounts the tree, Ref code derived from the Sentry event id) instead of a
 * white screen, and is reported to telemetry. A typed API error thrown during render (e.g. a
 * suspense query) shows its proper state (gated / permission / not found).
 *
 *   <AppErrorBoundary>{app}</AppErrorBoundary>
 *   // Expo Router per-route boundary:  export { RouteErrorBoundary as ErrorBoundary } from "@/errors";
 */
import { Component, type ErrorInfo, type ReactNode } from "react";
import { ScrollView } from "react-native";

import { ApiError } from "@/api";
import { useT } from "@/i18n";
import { reportError } from "@/telemetry";
import { ErrorState, shortReference } from "@/ui";

import { QueryErrorView } from "./QueryErrorView";

export interface CrashScreenProps {
  error: unknown;
  /** Sentry event id (the Ref code is derived from it). */
  eventId?: string | null;
  onRetry: () => void;
}

/** What the boundary shows. */
export function CrashScreen({ error, eventId, onRetry }: CrashScreenProps) {
  const t = useT("mobilePlatform.errors.crash");
  if (error instanceof ApiError) return <QueryErrorView error={error} onRetry={onRetry} />;
  return (
    <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: "center" }}>
      <ErrorState
        testID="crash-screen"
        title={t("title")}
        body={t("body")}
        reference={shortReference(eventId ?? null)}
        onRetry={onRetry}
      />
    </ScrollView>
  );
}

export interface AppErrorBoundaryProps {
  children: ReactNode;
  /** Called after "Try again" (e.g. reset the query cache). */
  onReset?: () => void;
  /** Replace the report (tests); default telemetry `reportError`. */
  report?: (error: unknown, context: Record<string, unknown>) => string | null;
}

interface State {
  error: unknown;
  eventId: string | null;
  hasError: boolean;
}

export class AppErrorBoundary extends Component<AppErrorBoundaryProps, State> {
  override state: State = { error: null, eventId: null, hasError: false };

  static getDerivedStateFromError(error: unknown): Partial<State> {
    return { error, hasError: true };
  }

  override componentDidCatch(error: unknown, info: ErrorInfo): void {
    // Expected API refusals are states, not crashes.
    if (error instanceof ApiError && !(error.status >= 500)) return;
    const report = this.props.report ?? reportError;
    const eventId = report(error, { componentStack: info.componentStack ?? null });
    this.setState({ eventId });
  }

  private reset = () => {
    this.setState({ error: null, eventId: null, hasError: false });
    this.props.onReset?.();
  };

  override render() {
    if (this.state.hasError) {
      return (
        <CrashScreen error={this.state.error} eventId={this.state.eventId} onRetry={this.reset} />
      );
    }
    return this.props.children;
  }
}

/** Expo Router's per-route `ErrorBoundary` export (props `{ error, retry }`). */
export function RouteErrorBoundary({ error, retry }: { error: Error; retry: () => Promise<void> }) {
  return <CrashScreen error={error} onRetry={() => void retry()} />;
}
