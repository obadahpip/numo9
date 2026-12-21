import { AppShell } from "@/components/AppShell";
import { HomeRedirect } from "@/home/HomeRedirect";
import { defineMessages } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";

const messages = defineMessages({
  title: { id: "home.title", defaultMessage: "Home", description: "Home page heading" },
});

/** Home outside an organisation: sends the user to their organisation or practice workspace. */
export default async function HomePage() {
  const fm = await getFormatMessage();
  return (
    <AppShell>
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(messages.title)}</h1>
      <HomeRedirect />
    </AppShell>
  );
}
