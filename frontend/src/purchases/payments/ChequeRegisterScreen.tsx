"use client";

/** The cheque register page (E-06-T14): `?batch=<id>` shows one batch's cheques. */
import { useSearchParams } from "next/navigation";

import { ChequeRegister } from "./ChequeRegister";

export function ChequeRegisterScreen({ org }: Readonly<{ org: string }>) {
  const batch = useSearchParams().get("batch") ?? undefined;
  return <ChequeRegister org={org} batch={batch} />;
}
