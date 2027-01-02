import { defineMessages } from "@/i18n";

/** Home page copy (Q-01-T09) — original Numo9 wording, for client review (Q-01-T01 message map). */
export const homeMessages = defineMessages({
  heroTitle: {
    id: "web.home.heroTitle",
    defaultMessage: "Canadian books, taxes and payroll in one place.",
    description: "Home page hero heading (the core promise)",
  },
  heroLead: {
    id: "web.home.heroLead",
    defaultMessage:
      "Free for your accountant, clear for you. GST/HST, QST and payroll built in, with prices you can read before you sign up.",
    description: "Home hero intro paragraph",
  },
  factTrial: {
    id: "web.home.factTrial",
    defaultMessage: "30-day free trial",
    description: "First of three facts under the hero buttons",
  },
  factCard: {
    id: "web.home.factCard",
    defaultMessage: "No card to start",
    description: "Second fact under the hero buttons",
  },
  factAccountants: {
    id: "web.home.factAccountants",
    defaultMessage: "Accountants always free",
    description: "Third fact under the hero buttons",
  },
  productsTitle: {
    id: "web.home.productsTitle",
    defaultMessage: "Five products, one ledger",
    description: "Home: product tiles heading",
  },
  productsLead: {
    id: "web.home.productsLead",
    defaultMessage:
      "Choose a package with the products you need. Practice tools and the client portal are always free.",
    description: "Home: product tiles intro",
  },
  explore: {
    id: "web.home.explore",
    defaultMessage: "Explore {product}",
    description: "Link on a product tile; {product} is the product name",
  },
  whyTitle: {
    id: "web.home.whyTitle",
    defaultMessage: "Built around how Canadian books really work",
    description: "Home: differentiators heading",
  },
  accountantTitle: {
    id: "web.home.accountantTitle",
    defaultMessage: "Accountants never pay.",
    description: "Accountant band heading",
  },
  accountantBody: {
    id: "web.home.accountantBody",
    defaultMessage:
      "A free practice, every client, one workspace. Your clients choose their own package.",
    description: "Accountant band body",
  },
  accountantCta: {
    id: "web.home.accountantCta",
    defaultMessage: "I'm an accountant",
    description: "Accountant band button (to the For Accountants page)",
  },
  ctaTitle: {
    id: "web.home.ctaTitle",
    defaultMessage: "Start your 30-day free trial",
    description: "Closing call-to-action band heading",
  },
  ctaBody: {
    id: "web.home.ctaBody",
    defaultMessage: "No card to start. Prices before GST/HST, shown up front.",
    description: "Closing call-to-action band body",
  },
  testimonialCaption: {
    id: "web.home.testimonialCaption",
    defaultMessage: "{name}, {role} — {organisation}",
    description: "Who said a testimonial: person, role, organisation",
  },
  testimonialsTitle: {
    id: "web.home.testimonialsTitle",
    defaultMessage: "What our clients say",
    description: "Heading of the testimonials section (only shown with genuine client quotes)",
  },
});
