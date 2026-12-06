import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RegisterScreen } from "@/payroll/stubs/RegisterScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

interface Query {
  run?: string;
  date_from?: string;
  date_to?: string;
  department?: string;
}

/** The payroll register with its tie-out and drill-down (N-05-T09), `/o/:org/payroll/register`. */
export default async function PayrollRegisterPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Query>;
}) {
  const { org } = await params;
  const query = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/register">
      <RegisterScreen
        org={org}
        initial={{
          run: query.run,
          date_from: query.date_from,
          date_to: query.date_to,
          department: query.department,
        }}
      />
    </AppShell>
  );
}
