import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { m } from "@/training/messages";
import { TrainingLibrary } from "@/training/TrainingLibrary";

/** Help › Training (T-03-T15), `/help/training`: the training library. */
export default async function TrainingPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.crumb)}>
      <TrainingLibrary />
    </AppShell>
  );
}
