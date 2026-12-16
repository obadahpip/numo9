/**
 * Y-01-T32: one place that turns any failed request into the right state (@/api typed errors):
 *
 *   if (query.error) return <QueryErrorView error={query.error} onRetry={query.refetch} />;
 *   // or, where a ReactNode is needed:  renderApiError(error, { onRetry, compact: true })
 *
 *   GatedError        → GatedScreen (GatedCard with the product from the response; never redirects)
 *   PermissionError   → PermissionScreen (the backend's reason)
 *   NotFoundError     → NotFoundScreen ("Not found in this organisation"; no data)
 *   UnauthenticatedError, ConflictError, RateLimitedError, RetryableError (5xx / network),
 *   ValidationError, anything else → ErrorState with cause, fix, "Try again" and Ref code.
 * Unexpected errors (not ApiError, or 5xx) are reported to telemetry once.
 */
import { useEffect, useRef, type ReactNode } from "react";

import {
  ApiError,
  ConflictError,
  GatedError,
  NotFoundError,
  PermissionError,
  RateLimitedError,
  RetryableError,
  UnauthenticatedError,
  ValidationError,
} from "@/api";
import { useT } from "@/i18n";
import { reportError } from "@/telemetry";
import { ErrorState, shortReference } from "@/ui";

import { GatedScreen, NotFoundScreen, PermissionScreen } from "./screens";

export interface ApiErrorViewOptions {
  onRetry?: () => void;
  retrying?: boolean;
  /** Inside a dashboard card instead of a whole screen. */
  compact?: boolean;
  /** For the 402 web link. */
  org?: string | null;
  packagesUrl?: string;
  canManage?: boolean;
  onOpenWeb?: (url: string) => void;
  onBack?: () => void;
}

export interface QueryErrorViewProps extends ApiErrorViewOptions {
  error: unknown;
  testID?: string;
}

/** Should this error reach Sentry? Expected refusals (402/403/404/400/401/409/429) don't. */
export function isUnexpectedError(error: unknown): boolean {
  if (!(error instanceof ApiError)) return true;
  return (
    error instanceof RetryableError && !(error instanceof RateLimitedError) && error.status >= 500
  );
}

function GenericError({
  error,
  onRetry,
  retrying,
  compact,
  testID,
}: QueryErrorViewProps & { error: unknown }) {
  const t = useT("mobilePlatform.errors");
  const reference = shortReference(error instanceof ApiError ? error.reference : null);
  let title: string | undefined;
  let body: string | undefined;
  if (error instanceof UnauthenticatedError) {
    title = t("session.title");
    body = t("session.body");
  } else if (error instanceof ConflictError) {
    title = t("conflict.title");
    body = t("conflict.body");
  } else if (error instanceof RateLimitedError) {
    title = t("rateLimited.title");
    body = t("rateLimited.body", { seconds: Math.ceil((error.retryAfterMs ?? 30_000) / 1000) });
  } else if (error instanceof RetryableError && error.status === 0) {
    title = t("network.title");
    body = t("network.body");
  } else if (error instanceof RetryableError) {
    title = t("server.title");
    body = t("server.body");
  } else if (error instanceof ValidationError) {
    title = t("validation.title");
    body = error.formErrors.join(" ") || t("validation.body");
  }
  return (
    <ErrorState
      testID={testID}
      title={title}
      body={body}
      reference={reference}
      onRetry={onRetry}
      retrying={retrying}
      compact={compact}
    />
  );
}

export function QueryErrorView(props: QueryErrorViewProps) {
  const { error } = props;
  const reported = useRef<unknown>(null);
  useEffect(() => {
    if (reported.current !== error && isUnexpectedError(error)) {
      reported.current = error;
      reportError(error, { source: "QueryErrorView" });
    }
  }, [error]);

  if (error instanceof GatedError) {
    return (
      <GatedScreen
        error={error}
        org={props.org}
        packagesUrl={props.packagesUrl}
        canManage={props.canManage}
        onOpenWeb={props.onOpenWeb}
        compact={props.compact}
      />
    );
  }
  if (error instanceof PermissionError) {
    return <PermissionScreen error={error} onBack={props.onBack} compact={props.compact} />;
  }
  if (error instanceof NotFoundError) {
    return (
      <NotFoundScreen reference={error.reference} onBack={props.onBack} compact={props.compact} />
    );
  }
  return <GenericError {...props} />;
}

/** `QueryErrorView` as a function, for places that take a ReactNode. */
export function renderApiError(error: unknown, options: ApiErrorViewOptions = {}): ReactNode {
  return <QueryErrorView error={error} {...options} />;
}
