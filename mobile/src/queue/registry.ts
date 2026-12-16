// Y-01-T23: job handlers, registered by feature modules at import time:
//
//   registerJobHandler("expense-draft", async ({ payload, orgId, headers }) =>
//     unwrap(api.POST("/api/v1/o/{org}/expense-claims", { params: { path: { org: orgId } },
//       body: payload, headers })));
import type { JobHandler, JobType } from "./types";

const handlers = new Map<string, JobHandler>();

/** Register (or replace) the sender of a job type. Returns a function that unregisters it. */
export function registerJobHandler<T extends JobType>(type: T, handler: JobHandler<T>): () => void {
  handlers.set(type, handler as unknown as JobHandler);
  return () => {
    if (handlers.get(type) === (handler as unknown as JobHandler)) handlers.delete(type);
  };
}

export function getJobHandler(type: string): JobHandler | undefined {
  return handlers.get(type);
}

/** Test-only. */
export function clearJobHandlers(): void {
  handlers.clear();
}
