import { defineMessages } from "@/i18n";

/** The transfer dialog (F-06-T07), its shortcut (F-06-T08) and the transfers lists. */
export const tm = defineMessages({
  title: {
    id: "banking.transfer.title",
    defaultMessage: "Transfer money",
    description: "Heading of the transfer dialog",
  },
  description: {
    id: "banking.transfer.description",
    defaultMessage:
      "Move money between two of your accounts: one entry, on both accounts. A credit-card payment from chequing is a transfer.",
    description: "Text under the transfer dialog's heading",
  },
  close: { id: "banking.transfer.close", defaultMessage: "Close", description: "× button" },
  presets: {
    id: "banking.transfer.presets",
    defaultMessage: "Presets",
    description: "Accessible name of the preset chips",
  },
  presetBetween: {
    id: "banking.transfer.presetBetween",
    defaultMessage: "Between my accounts",
    description: "Preset chip: choose both accounts yourself",
  },
  presetFundPettyCash: {
    id: "banking.transfer.presetFundPettyCash",
    defaultMessage: "Fund petty cash",
    description: "Preset chip: chequing → cash",
  },
  presetPayCreditCard: {
    id: "banking.transfer.presetPayCreditCard",
    defaultMessage: "Pay credit card",
    description: "Preset chip: chequing → credit card",
  },
  from: {
    id: "banking.transfer.from",
    defaultMessage: "From",
    description: "Picker: the account the money leaves",
  },
  to: {
    id: "banking.transfer.to",
    defaultMessage: "To",
    description: "Picker: the account the money goes to",
  },
  choose: {
    id: "banking.transfer.choose",
    defaultMessage: "Choose an account",
    description: "Empty option of an account picker",
  },
  balance: {
    id: "banking.transfer.balance",
    defaultMessage: "Balance: {amount}",
    description: "The account's ledger balance, under its picker",
  },
  swap: {
    id: "banking.transfer.swap",
    defaultMessage: "Swap accounts",
    description: "Button: swap From and To",
  },
  date: { id: "banking.transfer.date", defaultMessage: "Date", description: "Field" },
  amount: { id: "banking.transfer.amount", defaultMessage: "Amount", description: "Field" },
  reference: {
    id: "banking.transfer.reference",
    defaultMessage: "Reference",
    description: "Field (optional)",
  },
  save: {
    id: "banking.transfer.save",
    defaultMessage: "Transfer",
    description: "Button: save the transfer",
  },
  saving: {
    id: "banking.transfer.saving",
    defaultMessage: "Transferring…",
    description: "Button while saving",
  },
  cancel: { id: "banking.transfer.cancel", defaultMessage: "Cancel", description: "Button" },
  failed: {
    id: "banking.transfer.failed",
    defaultMessage: "The transfer couldn't be saved. Try again.",
    description: "Error saving a transfer",
  },
  loadFailed: {
    id: "banking.transfer.loadFailed",
    defaultMessage: "Your accounts couldn't be loaded.",
    description: "Error loading the accounts of the dialog",
  },
  needTwo: {
    id: "banking.transfer.needTwo",
    defaultMessage: "A transfer needs two accounts. Add another bank, card or cash account first.",
    description: "The organisation has fewer than two active accounts",
  },
  saved: {
    id: "banking.transfer.saved",
    defaultMessage: "{amount} transferred from {from} to {to}.",
    description: "Status after saving a transfer",
  },
  listTitle: {
    id: "banking.transfer.listTitle",
    defaultMessage: "Transfers",
    description: "Heading of the transfers list on an account page",
  },
  listEmpty: {
    id: "banking.transfer.listEmpty",
    defaultMessage: "No transfers in or out of this account yet.",
    description: "Empty transfers list",
  },
  colDate: { id: "banking.transfer.colDate", defaultMessage: "Date", description: "Column" },
  colDirection: {
    id: "banking.transfer.colDirection",
    defaultMessage: "From / to",
    description: "Column: the other account",
  },
  colReference: {
    id: "banking.transfer.colReference",
    defaultMessage: "Reference",
    description: "Column",
  },
  colIn: { id: "banking.transfer.colIn", defaultMessage: "In", description: "Column: money in" },
  colOut: {
    id: "banking.transfer.colOut",
    defaultMessage: "Out",
    description: "Column: money out",
  },
  fromAccount: {
    id: "banking.transfer.fromAccount",
    defaultMessage: "From {name}",
    description: "Transfers list: money came from this account",
  },
  toAccount: {
    id: "banking.transfer.toAccount",
    defaultMessage: "To {name}",
    description: "Transfers list: money went to this account",
  },
  voided: {
    id: "banking.transfer.voided",
    defaultMessage: "Voided",
    description: "Badge on a voided transfer",
  },
  newTransfer: {
    id: "banking.transfer.newTransfer",
    defaultMessage: "Transfer money",
    description: "Button opening the transfer dialog (Alt+T)",
  },
});
