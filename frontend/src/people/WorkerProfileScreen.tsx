"use client";

/**
 * The profile page's client part (M-01-T12): the profile with the SIN and bank account as
 * MaskedFields wired to the audited reveal (M-01-T13), and the assignment panel on Job & pay
 * (M-02-T11), the Leave tab's balances, ledger and adjustment (M-03-T14), and the Benefits & pay
 * items tab (N-03-T14), the classification badge in the header (N-11-T10), the Onboarding tab's
 * checklist (M-04-T11), the Tax tab's TD1 helper (M-04-T12) and the self-service access panel on
 * Overview (M-06-T11).
 * The Onboarding tab also links to the offboarding wizard (M-04-T09).
 */
import { LeaveBalancesTab } from "@/leave/LeaveBalancesTab";
import { WorkerPayItemsTab } from "@/payroll/items/WorkerPayItemsTab";
import { SelfServiceAccess } from "@/selfservice/SelfServiceAccess";

import { AssignmentPanel } from "./AssignmentPanel";
import { ChecklistPanel } from "./onboarding/ChecklistPanel";
import { OffboardingEntry } from "./onboarding/OffboardingWizard";
import { TD1Helper } from "./onboarding/TD1Helper";
import { ProfileClassification } from "./classification/ProfileClassification";
import { SensitiveField } from "./SensitiveField";
import { TABS, WorkerProfile, type ProfileTab } from "./WorkerProfile";

export function WorkerProfileScreen({ org, id, tab }: { org: string; id: string; tab?: string }) {
  const initialTab = (TABS as readonly string[]).includes(tab ?? "")
    ? (tab as ProfileTab)
    : undefined;
  return (
    <WorkerProfile
      org={org}
      id={id}
      initialTab={initialTab}
      renderSin={(worker) => (
        <SensitiveField org={org} workerId={worker.id} kind="sin" value={worker.sin} />
      )}
      renderBank={(worker) => (
        <SensitiveField org={org} workerId={worker.id} kind="bank" value={worker.bank} />
      )}
      renderJob={(worker) => <AssignmentPanel org={org} worker={worker} />}
      renderLeave={(worker) => <LeaveBalancesTab org={org} worker={worker} />}
      renderBenefits={(worker) => <WorkerPayItemsTab org={org} worker={worker} />}
      renderTax={(worker) => <TD1Helper org={org} workerId={worker.id} />}
      renderOnboarding={(worker) => (
        <div className="flex flex-col gap-4">
          <OffboardingEntry org={org} workerId={worker.id} />
          <ChecklistPanel org={org} workerId={worker.id} />
        </div>
      )}
      renderBadge={(worker) => <ProfileClassification org={org} workerId={worker.id} />}
      renderSelfService={(worker) => <SelfServiceAccess org={org} worker={worker} />}
    />
  );
}
