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

import { useT } from "@/i18n";
import { ConnectivityGate } from "@/net";
import { Icon, useTheme } from "@/ui";

import { DemoWatermark } from "./OrgStateBanner";
import { OrgSwitcherSheet } from "./OrgSwitcherSheet";
import { RaisedTabButton } from "./RaisedTabButton";
import { EMPLOYEE_TABS, OWNER_TABS, type Experience } from "./roles";
import { ShellHeader } from "./ShellHeader";
import { useShell } from "./ShellProvider";

export function ExperienceTabs({ experience }: { experience: Experience }) {
  const theme = useTheme();
  const t = useT("mobileShell.tabs");
  const router = useRouter();
  const shell = useShell();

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
          },
          tabBarLabelStyle: { fontSize: theme.typeScale.xs.fontSize },
          tabBarAllowFontScaling: true,
        }}
        screenLayout={({ children }) => (
          <ConnectivityGate>
            <View style={{ flex: 1 }}>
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
