"use client";

/**
 * Landing outside an organisation (`/`): sends the signed-in user to where they work — their
 * practice workspace when they act through a practice only, otherwise their first organisation's
 * Home. Signed-out visitors go to the sign-in page; a user with no organisation sees a short note.
 */
import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { defineMessages, useFormatMessage } from "@/i18n";
import { loadMe } from "@/org/me";
import { loadMyOrganisations, type MyOrganisation } from "@/org/myOrganisations";

const messages = defineMessages({
  opening: {
    id: "home.opening",
    defaultMessage: "Opening your workspace…",
    description: "Shown on / while the user's organisations load",
  },
  none: {
    id: "home.noOrganisationYet",
    defaultMessage: "You don't have an organisation yet. Ask your accountant to invite you, or",
    description:
      "Shown on / when the signed-in user belongs to no organisation; followed by the link 'start a free trial'",
  },
  trial: {
    id: "home.startTrial",
    defaultMessage: "start a free trial",
    description: "Link after 'You don't have an organisation yet. … or': opens the free-trial page",
  },
});

/** Where a signed-in person with no organisation of their own lands: the console for platform staff. */
export function landingWithoutOrganisation(me: { platform?: boolean } | null): string | null {
  return me?.platform ? "/console" : null;
}

export function landingFor(orgs: MyOrganisation[]): string | null {
  const direct = orgs.find((org) => org.membership);
  if (direct) return `/o/${direct.id}/home`;
  const practice = orgs.flatMap((org) => org.via_practices)[0];
  if (practice) return `/p/${practice.practice_id}/directory`;
  return null;
}

export function HomeRedirect() {
  const fm = useFormatMessage();
  const router = useRouter();
  const [empty, setEmpty] = useState(false);

  useEffect(() => {
    let live = true;
    Promise.all([loadMyOrganisations(), loadMe()])
      .then(([orgs, me]) => {
        if (!live) return;
        // Accounts bound by the 2FA policy set it up first: nothing else answers until then.
        if (me?.two_factor_setup_required) {
          router.replace("/account/security");
          return;
        }
        const target = landingFor(orgs) ?? landingWithoutOrganisation(me);
        if (target) router.replace(target);
        else setEmpty(true);
      })
      .catch(() => {
        if (live) router.replace("/login?next=%2F");
      });
    return () => {
      live = false;
    };
  }, [router]);

  if (!empty) return <p className="mt-2 text-sm text-fg-muted">{fm(messages.opening)}</p>;
  return (
    <p className="mt-2 text-sm text-fg-muted">
      {fm(messages.none)}
      <Link href="/free-trial" className="ms-1 font-semibold text-fg underline underline-offset-2">
        {fm(messages.trial)}
      </Link>
    </p>
  );
}
