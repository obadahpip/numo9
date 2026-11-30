import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ProjectPage } from "@/projects/ProjectPage";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A project (J-01-T09), `/o/:org/projects/:id`. */
export default async function ProjectRoute({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="projects">
      <ProjectPage org={org} id={id} />
    </AppShell>
  );
}
