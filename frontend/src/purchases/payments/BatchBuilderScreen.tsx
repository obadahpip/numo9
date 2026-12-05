"use client";

/** The batch builder page (E-06-T12), with the router for the new batch's URL. */
import { useRouter } from "next/navigation";

import { BatchBuilder } from "./BatchBuilder";

export function BatchBuilderScreen({
  org,
  date,
  search,
}: Readonly<{ org: string; date?: string; search?: string }>) {
  const router = useRouter();
  return (
    <BatchBuilder
      org={org}
      navigate={(href) => router.push(href)}
      initialDate={date}
      initialSearch={search}
    />
  );
}
