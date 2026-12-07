import type { FormatMessage } from "@/i18n";

import type { CaptchaConfig } from "../leads/captchaConfig";
import { LeadForm } from "../leads/LeadForm";

import { companyMessages as m } from "./messages";

/**
 * The contact form (Q-01-T19 slot, Q-02-T07 form): the Contact lead form (`LeadForm`, stored as a
 * `Lead`, routed and acknowledged — Q-02) and, when configured, the public address
 * (`NUMO9_CONTACT_EMAIL`) as another way to reach us.
 */
export function ContactFormSlot({
  fm,
  email,
  locale,
  captcha = null,
}: {
  fm: FormatMessage;
  email: string | null;
  locale: string;
  captcha?: CaptchaConfig | null;
}) {
  return (
    <div className="flex flex-col gap-6">
      <div className="rounded-web-card border border-web-rule bg-web-paper p-6 md:p-8">
        <LeadForm type="contact" locale={locale} captcha={captcha} headingLevel={3} />
      </div>
      {email ? (
        <p className="text-web-text-muted" data-testid="contact-email">
          <span className="me-1">{fm(m.formEmailAlternative)}</span>
          <a href={`mailto:${email}`} className="font-semibold text-web-link underline">
            {email}
          </a>
        </p>
      ) : null}
    </div>
  );
}

/** The public contact address, when configured (a plain address; anything else is ignored). */
export function contactEmail(raw = process.env.NUMO9_CONTACT_EMAIL): string | null {
  const value = raw?.trim() ?? "";
  return /^[^\s@<>"]+@[^\s@<>"]+\.[a-z]{2,}$/i.test(value) ? value : null;
}
