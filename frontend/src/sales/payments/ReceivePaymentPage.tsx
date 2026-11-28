"use client";

/** The Receive payment page (D-05-T09): the screen, with the router to open the new payment. */
import { useRouter } from "next/navigation";

import { ReceivePaymentScreen } from "./ReceivePaymentScreen";

export function ReceivePaymentPage({ org }: { org: string }) {
  const router = useRouter();
  return <ReceivePaymentScreen org={org} navigate={(href) => router.push(href)} />;
}
