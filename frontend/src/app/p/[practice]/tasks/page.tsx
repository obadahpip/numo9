import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { m } from "@/practice-tasks/messages";
import { TasksPage } from "@/practice-tasks/TasksPage";

interface Params {
  practice: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(m.title)} · Numo9` };
}

/** The practice's staff tasks (O-06-T08 …), `/p/:practice/tasks` (`?staff=<user id>|me|all`,
 * `?view=list`, `?open=yes` — open tasks only: the V-04 workload widget's drill-down, O-06-T11). */
export default async function PracticeTasksPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { practice } = await params;
  if (!UUID.test(practice)) notFound();
  const query = await searchParams;
  const staff = typeof query.staff === "string" ? query.staff : "me";
  const view = query.view === "list" ? "list" : "board";
  const fm = await getFormatMessage();
  return (
    <AppShell practice={practice} section={fm(m.breadcrumb)}>
      <TasksPage
        practice={practice}
        staff={
          staff === "all" || UUID.test(staff) || staff === "me" || staff === "unassigned"
            ? staff
            : "me"
        }
        view={view}
        open={query.open === "yes"}
      />
    </AppShell>
  );
}
