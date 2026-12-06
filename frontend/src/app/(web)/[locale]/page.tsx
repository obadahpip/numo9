import { defineMessages } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";

const messages = defineMessages({
  heroTitle: {
    id: "web.home.heroTitle",
    defaultMessage: "Canadian books, taxes and payroll in one place.",
    description: "Home page hero heading (the core promise)",
  },
});

/** Website home (Q-01-T05 skeleton; the full page is Q-01-T09). */
export default async function WebHomePage() {
  const fm = await getFormatMessage();
  return (
    <main id="main" className="mx-auto w-full max-w-web-container px-5 py-16">
      <h1 className="text-web-display-sm font-extrabold md:text-web-display-xl">
        {fm(messages.heroTitle)}
      </h1>
    </main>
  );
}
