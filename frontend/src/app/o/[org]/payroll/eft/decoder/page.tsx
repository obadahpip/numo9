import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { DecoderScreen } from "@/payroll/eft/DecoderScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/**
 * EFT file decoder (N-06-T10), `/o/:org/payroll/eft/decoder` — a developer / support page: a CPA
 * 005 file shown record by record. The shell's module stays Payroll settings (payroll.core).
 */
export default async function EftDecoderPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/settings">
      <DecoderScreen org={org} />
    </AppShell>
  );
}
