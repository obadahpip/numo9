"use client";

/** The leave approval inbox page's client part (M-03-T13). */
import { ApprovalInbox } from "./ApprovalInbox";

export function ApprovalInboxScreen({ org }: { org: string }) {
  return <ApprovalInbox org={org} />;
}
