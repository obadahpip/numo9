"use client";

/**
 * The profile page's client part (M-01-T12): the profile with the SIN and bank account as
 * MaskedFields wired to the audited reveal (M-01-T13).
 */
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
    />
  );
}
