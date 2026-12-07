import { defineMessages } from "@/i18n";

/** Gated states of the portal shop (P-03-T11). */
export const g = defineMessages({
  notOnboardedTitle: {
    id: "portalServices.gate.notOnboarded.title",
    defaultMessage: "Contact your accountant to buy",
    description: "The practice can't take online payments yet",
  },
  notOnboardedBody: {
    id: "portalServices.gate.notOnboarded.body",
    defaultMessage:
      "{practice} hasn't set up online payments yet, so these services can't be bought here. Ask them directly — nothing changes in your books until you do.",
    description: "The practice can't take online payments yet",
  },
  cannotBuy: {
    id: "portalServices.gate.cannotBuy",
    defaultMessage:
      'You can see these services, but buying them needs the permission "Buy services from your accountant". Ask an owner of the organisation.',
    description: "The person may see the shop but not buy",
  },
  billsRecorded: {
    id: "portalServices.gate.billsRecorded",
    defaultMessage:
      "When you buy, a bill from your accountant is recorded in your books and marked paid.",
    description: "What a purchase does in the organisation's books",
  },
  billsDisabled: {
    id: "portalServices.gate.billsDisabled",
    defaultMessage:
      "No bill is recorded in your books when you buy: that's turned off in Settings. Your receipt is emailed.",
    description: "Bills turned off in Settings",
  },
  noAccounting: {
    id: "portalServices.gate.noAccounting",
    defaultMessage:
      "Your package doesn't include Accounting, so no bill is recorded in your books when you buy. Your receipt is emailed.",
    description: "Organisation without Accounting",
  },
  seePackages: {
    id: "portalServices.gate.seePackages",
    defaultMessage: "See packages",
    description: "Link to the package and features page",
  },
  forbiddenTitle: {
    id: "portalServices.gate.forbidden.title",
    defaultMessage: "You can't see the services shop",
    description: "403 on the shop",
  },
  forbiddenBody: {
    id: "portalServices.gate.forbidden.body",
    defaultMessage:
      "Seeing and buying your accountant's services needs a permission you don't have here. Ask an owner of the organisation.",
    description: "403 on the shop",
  },
  notInPackageTitle: {
    id: "portalServices.gate.notInPackage.title",
    defaultMessage: "The services shop isn't in this organisation's package",
    description: "402 on the shop",
  },
  notInPackageBody: {
    id: "portalServices.gate.notInPackage.body",
    defaultMessage:
      "Everything you already have stays here and keeps working. See packages to compare.",
    description: "402 on the shop",
  },
});
