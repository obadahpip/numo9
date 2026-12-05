"use client";

/** The profile page's client part: the profile with its SIN / bank fields (M-01-T12 / T13). */
import { WorkerProfile } from "./WorkerProfile";

export function WorkerProfileScreen({ org, id }: { org: string; id: string }) {
  return <WorkerProfile org={org} id={id} />;
}
