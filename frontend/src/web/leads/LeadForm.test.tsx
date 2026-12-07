import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";

import enMessages from "../../../messages/en-CA.json";
import frMessages from "../../../messages/fr-CA.json";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { CONSENT_VERSION, LEADS_URL } from "./api";
import { captchaConfig } from "./captchaConfig";
import { LeadForm } from "./LeadForm";

const apiRequest = vi.fn();
vi.mock("@/auth/client", async (original) => ({
  ...(await original<typeof import("@/auth/client")>()),
  apiRequest: (...args: unknown[]) => apiRequest(...args),
}));

const received = { status: 202, body: { status: "received" } };

const wrap = (ui: React.ReactNode, locale = "en-CA") =>
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "fr-CA" ? frMessages : enMessages}>
      {ui}
    </NextIntlClientProvider>,
  );

function lastBody(): Record<string, unknown> {
  const [url, init] = apiRequest.mock.calls.at(-1)!;
  expect(url).toBe(LEADS_URL);
  expect(init.method).toBe("POST");
  return init.body as Record<string, unknown>;
}

describe("lead forms (Q-02-T07)", () => {
  beforeEach(() => {
    apiRequest.mockReset();
    window.sessionStorage.clear();
  });

  it("contact: inline errors and a focused summary, nothing sent until valid", async () => {
    const user = userEvent.setup();
    wrap(<LeadForm type="contact" locale="en" />);
    const email = screen.getByLabelText("Email");
    await user.type(email, "dana@mapleleaf");
    await user.tab(); // blur → inline error
    expect(email).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Enter an email address like name@example.ca.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Send message" }));
    expect(apiRequest).not.toHaveBeenCalled();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Fix 3 things to continue");
    await waitFor(() => expect(alert).toHaveFocus());
    expect(screen.getByText("Enter your name.")).toBeInTheDocument();
    expect(screen.getByText("Tell us how we can help.")).toBeInTheDocument();
  });

  it("contact: sends one request with source, consent version and honeypot; success replaces the form", async () => {
    window.sessionStorage.setItem(
      "numo9.firstTouch",
      JSON.stringify({ utm_source: "google", referral_source: "CPA-BC", landing_path: "/en" }),
    );
    let resolve: (value: unknown) => void = () => undefined;
    apiRequest.mockReturnValue(new Promise((r) => (resolve = r)));
    const user = userEvent.setup();
    const { container } = wrap(<LeadForm type="contact" locale="en" />);
    await user.type(screen.getByLabelText("Your name"), "Dana Lee");
    await user.type(screen.getByLabelText("Email"), "dana@mapleleafcpa.ca");
    await user.type(screen.getByLabelText("How can we help?"), "Moving 40 clients.");
    await user.click(screen.getByRole("checkbox", { name: /product news/ }));
    await user.click(screen.getByRole("button", { name: "Send message" }));
    const button = screen.getByRole("button", { name: "Sending…" });
    expect(button).toBeDisabled();
    await user.click(button); // a second click sends nothing
    expect(apiRequest).toHaveBeenCalledTimes(1);
    expect(lastBody()).toMatchObject({
      type: "contact",
      locale: "en-ca",
      name: "Dana Lee",
      email: "dana@mapleleafcpa.ca",
      message: "Moving 40 clients.",
      consent_marketing: true,
      consent_text_version: CONSENT_VERSION,
      website: "",
      captcha: "",
      utm_source: "google",
      referral_code: "CPA-BC",
      landing_path: "/en",
    });
    expect(container.querySelector('input[type="hidden"][name="utm_source"]')).toHaveValue(
      "google",
    );
    resolve(received);
    const heading = await screen.findByRole("heading", { name: "Thanks — we received it" });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(screen.getByText("We sent a confirmation to dana@mapleleafcpa.ca.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Send another message" }));
    expect(screen.getByLabelText("Your name")).toHaveValue("");
  });

  it("the honeypot is hidden from people and assistive technology", () => {
    const { container } = wrap(<LeadForm type="contact" locale="en" />);
    const trap = container.querySelector('input[name="website"]')!;
    expect(trap).toHaveAttribute("tabindex", "-1");
    expect(trap.closest('[aria-hidden="true"]')).not.toBeNull();
    expect(screen.queryByRole("textbox", { name: "Leave this field empty" })).toBeNull();
  });

  it("demo: preferred time radio group, optional date, required business and province", async () => {
    apiRequest.mockResolvedValue(received);
    const user = userEvent.setup();
    wrap(<LeadForm type="demo" locale="en" />);
    expect(screen.getByRole("group", { name: "Preferred time (Eastern)" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Any time" })).toBeChecked();
    await user.type(screen.getByLabelText("Your name"), "Sam Roy");
    await user.type(screen.getByLabelText("Work email"), "sam@birchlane.ca");
    await user.click(screen.getByRole("button", { name: "Request my demo" }));
    expect(apiRequest).not.toHaveBeenCalled();
    expect(screen.getByText("Enter your business name.")).toBeInTheDocument();
    expect(screen.getByText("Choose your province or territory.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Business name"), "Birch Lane Bakery Ltd.");
    await user.selectOptions(screen.getByLabelText("Province or territory"), "QC");
    await user.click(screen.getByRole("radio", { name: "Afternoon" }));
    await user.type(screen.getByLabelText(/^Phone/), "514 555 0101");
    await user.click(screen.getByRole("button", { name: "Request my demo" }));
    expect(lastBody()).toMatchObject({
      type: "demo",
      company: "Birch Lane Bakery Ltd.",
      province: "QC",
      preferred_time: "afternoon",
      preferred_date: null,
      phone: "514 555 0101",
    });
  });

  it("partner: firm name required; server field errors land on their field", async () => {
    apiRequest.mockResolvedValue({
      status: 400,
      body: { company: ["This field is required."], email: ["Enter a valid email address."] },
    });
    const user = userEvent.setup();
    wrap(<LeadForm type="partner" locale="en" />);
    await user.type(screen.getByLabelText("Your name"), "Priya Nair");
    await user.type(screen.getByLabelText("Email"), "priya@nairco.ca");
    await user.type(screen.getByLabelText("Firm name"), "Nair & Co.");
    await user.selectOptions(screen.getByLabelText("Province or territory"), "BC");
    await user.selectOptions(screen.getByLabelText(/Number of clients/), "25-100");
    await user.click(screen.getByRole("button", { name: "Send enquiry" }));
    expect(lastBody()).toMatchObject({
      type: "partner",
      company: "Nair & Co.",
      client_count: "25-100",
    });
    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByLabelText("Firm name")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Firm name")).toHaveValue("Nair & Co."); // values kept
  });

  it("newsletter: the consent box is unticked and required", async () => {
    apiRequest.mockResolvedValue(received);
    const user = userEvent.setup();
    wrap(<LeadForm type="newsletter" locale="en" />);
    const box = screen.getByRole("checkbox", { name: /send me the Numo9 newsletter/ });
    expect(box).not.toBeChecked();
    await user.type(screen.getByLabelText("Email"), "alex@example.ca");
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    expect(apiRequest).not.toHaveBeenCalled();
    expect(
      screen.getByText("Tick the box to confirm you want the newsletter."),
    ).toBeInTheDocument();
    await user.click(box);
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    expect(lastBody()).toMatchObject({
      type: "newsletter",
      email: "alex@example.ca",
      consent_newsletter: true,
      consent_text_version: CONSENT_VERSION,
    });
    expect(await screen.findByRole("heading", { name: "You're subscribed" })).toBeInTheDocument();
  });

  it("429, CAPTCHA refusal and network failure keep what was typed", async () => {
    const user = userEvent.setup();
    wrap(<LeadForm type="newsletter" locale="en" />);
    await user.type(screen.getByLabelText("Email"), "alex@example.ca");
    await user.click(screen.getByRole("checkbox"));
    apiRequest.mockResolvedValueOnce({ status: 429, body: { code: "leads.rate_limited" } });
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wait a minute");
    apiRequest.mockResolvedValueOnce({ status: 400, body: { code: "leads.captcha_failed" } });
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not a robot");
    apiRequest.mockResolvedValueOnce({ status: 0, body: {} });
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("try again");
    expect(screen.getByLabelText("Email")).toHaveValue("alex@example.ca");
  });

  it("French labels and locale", async () => {
    apiRequest.mockResolvedValue(received);
    const user = userEvent.setup();
    wrap(<LeadForm type="newsletter" locale="fr" />, "fr-CA");
    await user.type(screen.getByLabelText("Courriel"), "alex@example.ca");
    await user.click(screen.getByRole("checkbox", { name: /infolettre/ }));
    await user.click(screen.getByRole("button", { name: "M’abonner" }));
    expect(lastBody()).toMatchObject({ locale: "fr-ca" });
  });

  it("French demo request sends locale fr-ca (X-03-T10)", async () => {
    apiRequest.mockResolvedValue(received);
    const user = userEvent.setup();
    wrap(<LeadForm type="demo" locale="fr-CA" />, "fr-CA");
    await user.type(screen.getByLabelText("Votre nom"), "Élise Tremblay");
    await user.type(screen.getByLabelText("Courriel professionnel"), "elise@cabinet.ca");
    await user.type(screen.getByLabelText("Nom de l’entreprise"), "Cabinet Tremblay CPA");
    await user.selectOptions(screen.getByLabelText("Province ou territoire"), "QC");
    await user.click(screen.getByRole("button", { name: "Demander ma démo" }));
    expect(lastBody()).toMatchObject({ type: "demo", province: "QC", locale: "fr-ca" });
  });

  it.each(["contact", "demo", "partner", "newsletter"] as const)(
    "%s form has no axe violations, also with errors shown",
    async (type) => {
      const user = userEvent.setup();
      const { container } = wrap(<LeadForm type={type} locale="en" />);
      await expectNoAxeViolations(container);
      await user.click(screen.getByRole("button", { name: /Send|Request|Subscribe/ }));
      await expectNoAxeViolations(container);
    },
  );

  it("CAPTCHA config only with a provider and a site key", () => {
    expect(captchaConfig(undefined, undefined)).toBeNull();
    expect(captchaConfig("turnstile", "")).toBeNull();
    expect(captchaConfig("recaptcha", "key")).toBeNull();
    expect(captchaConfig(" Turnstile ", "0x4AAA")).toEqual({
      provider: "turnstile",
      siteKey: "0x4AAA",
    });
    const { container } = wrap(<LeadForm type="contact" locale="en" />);
    expect(container.querySelector('[data-testid="lead-captcha"]')).toBeNull();
  });
});
