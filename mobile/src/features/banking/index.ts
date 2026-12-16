// Y-02-T08…T11: banking — bank accounts (More → Banking, /banking), an account's transactions
// (/banking/<id>), a transaction (/bank-transactions/<id>) and Spend / Receive money
// (/spend-money, /receive-money; the Capture hub opens them with `SpendReceiveScreen mode`).
export { AccountTransactionsScreen, rangeDates } from "./AccountTransactionsScreen";
export {
  BankAccountsScreen,
  bankingWebUrl,
  displayBalance,
  isNegativeAsset,
  NegativeExplanation,
} from "./BankAccountsScreen";
export { negativeCashOf, projectedNegative, type NegativeCash } from "./negativeCash";
export { bankingKey, useBankAccounts, useRegister } from "./queries";
export {
  ReceiveMoneyScreen,
  SpendMoneyScreen,
  SpendReceiveScreen,
  transactionBody,
  type SpendReceiveMode,
  type SpendReceiveScreenProps,
} from "./SpendReceiveScreen";
export { TransactionDetailScreen } from "./TransactionDetailScreen";
export type { BankAccountRow, RegisterRow } from "./types";

/** More → Banking: the route the More tab's "Banking" row opens. */
export const BANKING_ROUTE = "/banking";
