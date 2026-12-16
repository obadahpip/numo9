// Y-03-T21: time entries go through the send queue ("timesheet-entry", ADR-0024): add, edit and
// delete are kept on the phone when the connection drops and sent once it is back. No duplicates:
// a new entry is sent with the job's Idempotency-Key on every attempt (the server makes ONE entry
// per key); an edit is a PATCH of the same values (idempotent); a delete that finds the entry
// already gone (404 — an earlier attempt deleted it) counts as done.
import { NotFoundError, type ApiClient } from "@/api";
import { registerJobHandler, type JsonObject } from "@/queue";
import { appApiClient } from "@/shell/api";

import { sendJob, type JobOutcome } from "@/features/expenses/sendJob";

import { createEntry, deleteEntry, updateEntry, type EntryInput } from "./api";

export const TIMESHEET_ENTRY = "timesheet-entry" as const;

export type TimesheetJobPayload =
  | { op: "create"; entry: EntryInput }
  | { op: "update"; id: string; entry: Partial<EntryInput> }
  | { op: "delete"; id: string };

let client: () => ApiClient = appApiClient;

/** The client the job handler sends with (the screen's own client: tests, previews). */
export function setTimesheetClient(next: () => ApiClient): void {
  client = next;
}

registerJobHandler(TIMESHEET_ENTRY, async ({ payload, orgId, headers }) => {
  const job = payload as unknown as TimesheetJobPayload;
  const api = client();
  if (job.op === "create") {
    const made = await createEntry(api, orgId, job.entry, headers);
    return { id: made.id };
  }
  if (job.op === "update") {
    const saved = await updateEntry(api, orgId, job.id, job.entry, headers);
    return { id: saved.id };
  }
  try {
    await deleteEntry(api, orgId, job.id, headers);
  } catch (error) {
    if (!(error instanceof NotFoundError)) throw error;
  }
  return { id: job.id };
});

/** Queue the add / edit / delete and wait for its first answer. */
export function sendTimesheetJob(
  orgId: string,
  job: TimesheetJobPayload,
  description: string,
): Promise<JobOutcome> {
  return sendJob(TIMESHEET_ENTRY, orgId, job as unknown as JsonObject, description);
}
