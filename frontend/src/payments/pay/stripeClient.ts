/**
 * Stripe.js for the pay page (P-02-T12): the Payment Element (card, Apple Pay / Google Pay, PAD)
 * on the organisation's connected account (direct charge — `stripeAccount`). Card and bank
 * details go from the browser to Stripe only; Numo9 never sees them (PCI SAQ-A).
 */
export interface MountedPayment {
  /** Confirm the payment in the element; resolves with Stripe's intent status or an error. */
  confirm: (returnUrl: string) => Promise<{ status?: string; error?: string }>;
  destroy: () => void;
}

export async function mountPaymentElement(
  container: HTMLElement,
  options: { publishableKey: string; stripeAccount: string; clientSecret: string; locale: string },
): Promise<MountedPayment> {
  const { loadStripe } = await import("@stripe/stripe-js");
  const stripe = await loadStripe(options.publishableKey, { stripeAccount: options.stripeAccount });
  if (!stripe) throw new Error("Stripe.js couldn't load");
  const elements = stripe.elements({
    clientSecret: options.clientSecret,
    locale: options.locale.startsWith("fr") ? "fr-CA" : "en",
    appearance: { theme: "stripe", variables: { colorPrimary: "#111111", borderRadius: "6px" } },
  });
  const element = elements.create("payment", { layout: "tabs" });
  element.mount(container);
  return {
    confirm: async (returnUrl: string) => {
      const result = await stripe.confirmPayment({
        elements,
        redirect: "if_required",
        confirmParams: { return_url: returnUrl },
      });
      if (result.error) return { error: result.error.message ?? "" };
      return { status: result.paymentIntent?.status };
    },
    destroy: () => element.destroy(),
  };
}

/** P-04-T09: the Payment Element in setup mode (a SetupIntent: PAD mandate or card saved for
 * automatic payments) — Stripe shows the PAD agreement; details go to Stripe only. */
export interface MountedSetup {
  confirm: (returnUrl: string) => Promise<{ status?: string; error?: string }>;
  destroy: () => void;
}

export async function mountSetupElement(
  container: HTMLElement,
  options: { publishableKey: string; stripeAccount: string; clientSecret: string; locale: string },
): Promise<MountedSetup> {
  const { loadStripe } = await import("@stripe/stripe-js");
  const stripe = await loadStripe(options.publishableKey, { stripeAccount: options.stripeAccount });
  if (!stripe) throw new Error("Stripe.js couldn't load");
  const elements = stripe.elements({
    clientSecret: options.clientSecret,
    locale: options.locale.startsWith("fr") ? "fr-CA" : "en",
    appearance: { theme: "stripe", variables: { colorPrimary: "#111111", borderRadius: "6px" } },
  });
  const element = elements.create("payment", { layout: "tabs" });
  element.mount(container);
  return {
    confirm: async (returnUrl: string) => {
      const result = await stripe.confirmSetup({
        elements,
        redirect: "if_required",
        confirmParams: { return_url: returnUrl },
      });
      if (result.error) return { error: result.error.message ?? "" };
      return { status: result.setupIntent?.status };
    },
    destroy: () => element.destroy(),
  };
}
