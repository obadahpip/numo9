"use client";

/** Link from Payroll settings to the statutory holiday calendar (N-13-T11). */
import Link from "next/link";

import { useFormatMessage } from "@/i18n";

import { hm } from "./messages";

export function HolidayCalendarLink({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  return (
    <Link
      href={`/o/${org}/payroll/settings/holidays`}
      className="self-start text-sm font-semibold text-fg underline underline-offset-2"
    >
      {fm(hm.title)}
    </Link>
  );
}
