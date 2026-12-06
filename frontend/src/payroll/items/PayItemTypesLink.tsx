"use client";

/** Link from Payroll settings to the earnings, deductions & benefits types (N-03-T13). */
import Link from "next/link";

import { useFormatMessage } from "@/i18n";

import { im } from "./messages";

export function PayItemTypesLink({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  return (
    <Link
      href={`/o/${org}/payroll/settings/items`}
      className="self-start text-sm font-semibold text-fg underline underline-offset-2"
    >
      {fm(im.title)}
    </Link>
  );
}
