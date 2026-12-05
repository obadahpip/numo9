"use client";

/** The add-employee page's client part (M-01-T14). */
import { AddWorkerWizard } from "./AddWorkerWizard";

export function AddWorkerWizardScreen({ org, resumeId }: { org: string; resumeId?: string }) {
  return <AddWorkerWizard org={org} resumeId={resumeId} />;
}
