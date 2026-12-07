import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { m } from "@/training/messages";
import { TrainingPlayer } from "@/training/TrainingPlayer";

interface Params {
  session: string;
}

/** Help › Training › a session (T-03-T15), `/help/training/S04?t=840`: the player. */
export default async function TrainingSessionPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ t?: string }>;
}) {
  const { session } = await params;
  const { t } = await searchParams;
  const start = Number.parseInt(t ?? "0", 10);
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.crumb)}>
      <TrainingPlayer session={session} start={Number.isFinite(start) && start > 0 ? start : 0} />
    </AppShell>
  );
}
