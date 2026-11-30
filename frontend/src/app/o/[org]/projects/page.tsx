import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ProjectList } from "@/projects/ProjectList";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Projects (J-01-T09), `/o/:org/projects`. */
export default async function ProjectsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="projects">
      <ProjectList org={org} />
    </AppShell>
  );
}
