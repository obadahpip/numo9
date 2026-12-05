"use client";

/**
 * The profile page's client part (M-01-T12): the profile with the SIN and bank account as
 * MaskedFields wired to the audited reveal (M-01-T13), and the assignment panel on Job & pay
 * (M-02-T11), and the Leave tab's balances, ledger and adjustment (M-03-T14).
 */
import { LeaveBalancesTab } from "@/leave/LeaveBalancesTab";

import { AssignmentPanel } from "./AssignmentPanel";
import { SensitiveField } from "./SensitiveField";
import { WorkerProfile } from "./WorkerProfile";

export function WorkerProfileScreen({ org, id }: { org: string; id: string }) {
  return (
    <WorkerProfile
      org={org}
      id={id}
      renderSin={(worker) => (
        <SensitiveField org={org} workerId={worker.id} kind="sin" value={worker.sin} />
      )}
      renderBank={(worker) => (
        <SensitiveField org={org} workerId={worker.id} kind="bank" value={worker.bank} />
      )}
      renderJob={(worker) => <AssignmentPanel org={org} worker={worker} />}
      renderLeave={(worker) => <LeaveBalancesTab org={org} worker={worker} />}
    />
  );
}
