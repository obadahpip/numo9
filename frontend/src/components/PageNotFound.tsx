"use client";

/**
 * The 404 page for client-side guards (an organisation the person does not belong to, the
 * platform console for anyone who isn't platform staff): the same panel as `app/not-found.tsx`,
 * full page, with no application chrome around it — nothing about the place leaks.
 */
import { BUTTON_BASE, ExplainPanel, FullPage } from "@numo9/ui";
import Link from "next/link";

import { NotFoundSearch } from "@/components/NotFoundSearch";
import { defineMessages, useFormatMessage } from "@/i18n";

const messages = defineMessages({
  title: {
    id: "shell.notFound.title",
    defaultMessage: "We can't find that page",
    description: "Heading of the 404 page shown by a client-side guard",
  },
  body: {
    id: "shell.notFound.body",
    defaultMessage:
      "The address may be mistyped, or the page may have moved. Search for the page or go to Home.",
    description: "Explanation on the 404 page shown by a client-side guard",
  },
  home: { id: "shell.notFound.home", defaultMessage: "Go to Home", description: "Link Home" },
});

export function PageNotFound() {
  const fm = useFormatMessage();
  return (
    <FullPage>
      <ExplainPanel
        className="bg-surface! text-fg!"
        kind="notFound"
        headingLevel={1}
        title={fm(messages.title)}
        body={fm(messages.body)}
        actions={[
          <Link
            key="home"
            href="/"
            className={`${BUTTON_BASE} min-h-touch-target border border-border-strong px-4 text-sm`}
          >
            {fm(messages.home)}
          </Link>,
        ]}
      >
        <NotFoundSearch />
      </ExplainPanel>
    </FullPage>
  );
}
