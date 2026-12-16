// Y-01-T20: the bottom tabs of one experience — app/(owner)/_layout.tsx and
// app/(employee)/_layout.tsx are this component with their experience.
//
// - Every tab of the experience is declared; tabsForRole() decides which are shown (`href: null`
//   hides the others — Y-02-T46 refines the limited roles there).
// - The tab content sits inside <ConnectivityGate> (ADR-0024: offline → "You're offline" with the
//   items waiting and Retry); the header stays (organisation, search, bell).
// - Not the shown experience (role switcher, organisation switch) → its Home; no organisation
//   chosen → "/" (the chooser).
import { Redirect, Tabs, useRouter } from "expo-router";
import { View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useT } from "@/i18n";
import { ConnectivityGate } from "@/net";
import { Icon, ScreenReaderHeading, useTheme } from "@/ui";

import { DemoWatermark } from "./OrgStateBanner";
import { OrgSwitcherSheet } from "./OrgSwitcherSheet";
import { RaisedTabButton } from "./RaisedTabButton";
import { EMPLOYEE_TABS, OWNER_TABS, type Experience } from "./roles";
import { ShellHeader } from "./ShellHeader";
import { useShell } from "./ShellProvider";

/** React Navigation's bottom tab bar height (UIKit), without the safe-area inset. */
const TAB_BAR_HEIGHT = 49;

export function ExperienceTabs({ experience }: { experience: Experience }) {
  const theme = useTheme();
  const t = useT("mobileShell.tabs");
  const router = useRouter();
  const shell = useShell();
  const insets = useSafeAreaInsets();

  if (shell.status !== "ready" && shell.status !== "loading") return <Redirect href="/" />;
  if (shell.status === "ready" && shell.experience !== experience && shell.homeRoute) {
    return <Redirect href={shell.homeRoute} />;
  }

  const all = experience === "owner" ? OWNER_TABS : EMPLOYEE_TABS;
  const shown = new Set((shell.tabs.length > 0 ? shell.tabs : all).map((tab) => tab.name));

  return (
    <>
      <Tabs
        screenOptions={{
          header: () => (
            <ShellHeader
              onOpenOrgSwitcher={shell.openOrgSwitcher}
              onOpenSearch={() => router.push("/search")}
              onOpenNotifications={() => router.push("/notifications")}
            />
          ),
          tabBarActiveTintColor: theme.colors.text.default,
          tabBarInactiveTintColor: theme.colors.text.muted,
          tabBarStyle: {
            backgroundColor: theme.colors.surface.default,
            borderTopColor: theme.colors.border.default,
            // Y-02-T48: the bar's fixed UIKit height (49) cuts the labels at a large text size:
            // it grows with them instead (never shorter than the default).
            height: undefined,
            minHeight: TAB_BAR_HEIGHT + insets.bottom,
          },
          tabBarLabelStyle: { fontSize: theme.typeScale.xs.fontSize },
          tabBarAllowFontScaling: true,
        }}
        screenLayout={({ children, options }) => (
          <ConnectivityGate>
            <View style={{ flex: 1 }}>
              {/* Y-02-T48: the tab's name as the screen's first heading for screen readers (the
                  visible header shows the organisation, not a title). */}
              {typeof options.title === "string" ? (
                <ScreenReaderHeading label={options.title} testID="tab-heading" />
              ) : null}
              {children}
              <DemoWatermark />
            </View>
          </ConnectivityGate>
        )}
      >
        {all.map((tab) => (
          <Tabs.Screen
            key={tab.name}
            name={tab.name}
            options={{
              title: t(tab.labelKey),
              href: shown.has(tab.name) ? undefined : null,
              tabBarButtonTestID: `tab-${tab.name}`,
              tabBarIcon: ({ color }) => (
                <Icon
                  name={tab.icon}
                  size={tab.raised ? 26 : 22}
                  color={tab.raised ? theme.colors.text.onAccent : String(color)}
                />
              ),
              // expo-router refuses `href: null` together with `tabBarButton`: a raised tab the
              // role hides (Capture for a limited role) is simply hidden.
              ...(tab.raised && shown.has(tab.name)
                ? {
                    tabBarButton: (props) => <RaisedTabButton {...props} />,
                    tabBarShowLabel: false,
                    tabBarAccessibilityLabel: t(tab.labelKey),
                  }
                : {}),
            }}
          />
        ))}
      </Tabs>
      <OrgSwitcherSheet />
    </>
  );
}
