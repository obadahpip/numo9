import { AppShell } from "@/components/AppShell";
import { PracticeRedirect } from "@/home/PracticeRedirect";

/** `/p`: the person's practice workspace (the 404 page when they have none). */
export default function PracticeIndexPage() {
  return (
    <AppShell>
      <PracticeRedirect />
    </AppShell>
  );
}
