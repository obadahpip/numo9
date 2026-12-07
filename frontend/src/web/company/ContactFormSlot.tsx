import type { FormatMessage } from "@/i18n";

import { companyMessages as m } from "./messages";

/**
 * Where the contact form goes (Q-01-T19). The form, its storage, spam protection and routing are
 * Q-02 (lead capture: `Lead`, `/api/public/v1/leads/`); until Q-02 ships, this slot says plainly
 * that the form is coming and offers the configured address (`NUMO9_CONTACT_EMAIL`), if any.
 * Q-02-T07 replaces this component's body with its Contact form — the page needs no change.
 */
export function ContactFormSlot({ fm, email }: { fm: FormatMessage; email: string | null }) {
  return (
    <div
      role="status"
      data-testid="contact-form-pending"
      className="rounded-web-card border-2 border-dashed border-web-rule bg-web-paper p-6 md:p-8"
    >
      <p className="text-lg font-bold">{fm(m.formPending)}</p>
      <p className="mt-2 text-web-text-muted">
        {email ? (
          <>
            {fm(m.formPendingEmail)}{" "}
            <a href={`mailto:${email}`} className="font-semibold text-web-link underline">
              {email}
            </a>
          </>
        ) : (
          fm(m.formPendingNoEmail)
        )}
      </p>
    </div>
  );
}

/** The public contact address, when configured (a plain address; anything else is ignored). */
export function contactEmail(raw = process.env.NUMO9_CONTACT_EMAIL): string | null {
  const value = raw?.trim() ?? "";
  return /^[^\s@<>"]+@[^\s@<>"]+\.[a-z]{2,}$/i.test(value) ? value : null;
}
