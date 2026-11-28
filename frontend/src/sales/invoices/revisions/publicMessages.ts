import { defineMessages } from "@/i18n";

/** The public invoice page (D-03b-T23), `/i/<token>`. */
export const pim = defineMessages({
  pageTitle: {
    id: "sales.publicInvoice.pageTitle",
    defaultMessage: "Invoice · Numo9",
    description: "Browser tab title of the public invoice page",
  },
  title: {
    id: "sales.publicInvoice.title",
    defaultMessage: "Invoice {number}",
    description: "Heading",
  },
  revisedTitle: {
    id: "sales.publicInvoice.revisedTitle",
    defaultMessage: "This invoice was revised",
    description: "Notice heading when the link was for a superseded revision",
  },
  revisedBody: {
    id: "sales.publicInvoice.revisedBody",
    defaultMessage:
      "The link you opened was for invoice {sent}. It was replaced by {number} on {date}: this is the current version. Pay the amount shown here.",
    description: "Notice body",
  },
  forCustomer: {
    id: "sales.publicInvoice.forCustomer",
    defaultMessage: "For {customer}, dated {date}",
    description: "Who the invoice is for",
  },
  due: {
    id: "sales.publicInvoice.due",
    defaultMessage: "Due {date}",
    description: "Due date",
  },
  total: {
    id: "sales.publicInvoice.total",
    defaultMessage: "Total {amount}",
    description: "Invoice total",
  },
  amountDue: {
    id: "sales.publicInvoice.amountDue",
    defaultMessage: "Amount due {amount}",
    description: "Amount still due",
  },
  viewPdf: {
    id: "sales.publicInvoice.viewPdf",
    defaultMessage: "View invoice {number} (PDF)",
    description: "Link to the current PDF",
  },
  missing: {
    id: "sales.publicInvoice.missing",
    defaultMessage: "This invoice link isn't valid any more.",
    description: "Bad or void link",
  },
  askAgain: {
    id: "sales.publicInvoice.askAgain",
    defaultMessage: "Ask the sender for a new link to the invoice.",
    description: "What to do",
  },
  loadFailed: {
    id: "sales.publicInvoice.loadFailed",
    defaultMessage: "The invoice couldn't be loaded.",
    description: "Error",
  },
  retry: { id: "sales.publicInvoice.retry", defaultMessage: "Try again", description: "Button" },
});
