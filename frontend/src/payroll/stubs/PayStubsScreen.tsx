"use client";

/** The pay stubs page: the run's stubs, the viewer and the re-issue action (N-05-T09, T10). */
import { ReissueDialog } from "./ReissueDialog";
import { RunStubsScreen } from "./RunStubsScreen";

export function PayStubsScreen({
  org,
  runId,
  initialStub,
}: Readonly<{ org: string; runId: string; initialStub?: string }>) {
  return (
    <RunStubsScreen
      org={org}
      runId={runId}
      initialStub={initialStub}
      renderActions={(stub, reload) => <ReissueDialog org={org} stub={stub} onDone={reload} />}
    />
  );
}
