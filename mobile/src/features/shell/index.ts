// Y-01-T20 / T21: the signed-in shell — import from "@/features/shell".
export { ExperienceTabs } from "./ExperienceTabs";
export { NoOrganisationsScreen, OrgChooserScreen, ShellGate } from "./ShellGate";
export { OrgAvatar, orgInitials } from "./OrgAvatar";
export { OrgList, OrgSwitcherSheet, roleLabel } from "./OrgSwitcherSheet";
export {
  checkEmployee,
  employeeQueryKey,
  fetchEmployee,
  organisationsQueryKey,
  useEmployeeCheck,
  useOrganisations,
  type EmployeeSummary,
  type MyOrganisation,
} from "./organisations";
export { PlaceholderScreen, type PlaceholderKey } from "./PlaceholderScreen";
export { RaisedTabButton } from "./RaisedTabButton";
export {
  EMPLOYEE_TABS,
  EXPERIENCE_HOME,
  OWNER_TABS,
  experiencesFor,
  needsEmployeeCheck,
  tabsForRole,
  type EmployeeTab,
  type Experience,
  type OwnerTab,
  type TabName,
  type TabSpec,
} from "./roles";
export { RoleSwitcher, ShellHeader, unreadCountKey, useUnreadCount } from "./ShellHeader";
export { ShellProvider, useShell, type ShellStatus, type ShellValue } from "./ShellProvider";
export { DemoWatermark, OrgStateBanner } from "./OrgStateBanner";
