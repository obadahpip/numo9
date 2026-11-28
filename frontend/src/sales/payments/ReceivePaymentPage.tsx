"use client";

/** The Receive payment page (D-05-T09): the screen, with the router to open the new payment;
 * `invoice` prefills it from that invoice (D-05-T10). */
import { useRouter } from "next/navigation";

import { ReceivePaymentScreen } from "./ReceivePaymentScreen";

export function ReceivePaymentPage({ org, invoice }: { org: string; invoice?: string }) {
  const router = useRouter();
  return (
    <ReceivePaymentScreen org={org} invoice={invoice} navigate={(href) => router.push(href)} />
  );
}
