import { notFound, redirect } from "next/navigation";

import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Tax → CCA schedule (I-03-T20): opens the tax year ending this calendar year. */
export default async function CcaPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  redirect(`/o/${org}/tax/cca/${new Date().getFullYear()}`);
}
