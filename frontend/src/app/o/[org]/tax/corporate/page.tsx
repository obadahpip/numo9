import { notFound, redirect } from "next/navigation";

import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Tax → Corporate tax (G-08-T15): opens the tax year ending this calendar year. */
export default async function CorporateTaxIndex({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  redirect(`/o/${org}/tax/corporate/${new Date().getFullYear()}`);
}
