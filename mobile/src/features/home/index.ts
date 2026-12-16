// Y-01-T20: Home screens (placeholders until Y-01-T34).
import { createElement } from "react";

import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

export function OwnerHomeScreen() {
  return createElement(PlaceholderScreen, { screen: "home", icon: "home" });
}

export function EmployeeHomeScreen() {
  return createElement(PlaceholderScreen, { screen: "home", icon: "home" });
}
