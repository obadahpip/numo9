"use client";

/**
 * `/p` without a practice id: sends the person to their practice (the first one, as the API
 * orders them); someone with no practice gets the 404 panel; signed-out visitors sign in.
 */
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { PageNotFound } from "@/components/PageNotFound";
import { defineMessages, useFormatMessage } from "@/i18n";
import { directoryPractice, loadMyOrganisations } from "@/org/myOrganisations";
import { practiceHomeUrl } from "@/routing/routes";

const messages = defineMessages({
  opening: {
    id: "home.openingPractice",
    defaultMessage: "Opening your practice…",
    description: "Shown on /p while the person's practices load",
  },
});

export function PracticeRedirect() {
  const fm = useFormatMessage();
  const router = useRouter();
  const [none, setNone] = useState(false);

  useEffect(() => {
    let live = true;
    loadMyOrganisations()
      .then((orgs) => {
        if (!live) return;
        const practice = directoryPractice(orgs);
        if (practice) router.replace(practiceHomeUrl(practice));
        else setNone(true);
      })
      .catch(() => {
        if (live) router.replace("/login?next=%2Fp");
      });
    return () => {
      live = false;
    };
  }, [router]);

  if (none) return <PageNotFound />;
  return <p className="text-sm text-fg-muted">{fm(messages.opening)}</p>;
}
