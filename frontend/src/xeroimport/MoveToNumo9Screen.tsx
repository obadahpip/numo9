"use client";

/** The Move to Numo9 screen (T-01-T25 …): the wizard with the later steps plugged in. */
import { MoveToNumo9 } from "./MoveToNumo9";
import { DryRunReport } from "./DryRunReport";
import { FinaliseStep } from "./FinaliseStep";
import { ImportAuditReport } from "./ImportAuditReport";
import { ImportExceptions } from "./ImportExceptions";
import { ImportStep } from "./ImportStep";
import { ReviewStep } from "./ReviewStep";
import { UndoImport } from "./UndoImport";

export function MoveToNumo9Screen({ org }: { org: string }) {
  return (
    <MoveToNumo9
      org={org}
      renderStep={(step, slot) =>
        step === "review" ? (
          <ReviewStep org={org} batch={slot.batch} reload={slot.reload} />
        ) : step === "dry_run" ? (
          <DryRunReport org={org} batch={slot.batch} onImport={() => slot.goTo("import")} />
        ) : step === "import" ? (
          <ImportStep
            org={org}
            batch={slot.batch}
            reload={slot.reload}
            extra={
              <>
                <ImportExceptions org={org} batch={slot.batch} />
                <ImportAuditReport org={org} batch={slot.batch} />
                <UndoImport org={org} batch={slot.batch} onUndone={slot.reload} />
              </>
            }
          />
        ) : step === "finalise" ? (
          <FinaliseStep org={org} batch={slot.batch} reload={slot.reload} />
        ) : null
      }
    />
  );
}
