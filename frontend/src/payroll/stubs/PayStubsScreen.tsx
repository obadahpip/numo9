"use client";

/** The pay stubs page: the run's stubs and the viewer (N-05-T09). */
import { RunStubsScreen } from "./RunStubsScreen";

export function PayStubsScreen({
  org,
  runId,
  initialStub,
}: Readonly<{ org: string; runId: string; initialStub?: string }>) {
  return <RunStubsScreen org={org} runId={runId} initialStub={initialStub} />;
}
