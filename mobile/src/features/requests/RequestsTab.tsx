// Y-03-T10 / T13: the Requests tab — composable sections. Leave comes first (balances summary,
// "Request time off", your requests with a status filter); the expense claims section is a slot
// the expenses feature fills (ExpenseClaimsSection in ./ExpenseClaimsSection, `null` until then).
// Add a section by adding it to REQUESTS_SECTIONS. Y-03-T25: after the employment ended the
// sections (and every "new request" action) are replaced by the read-only banner.
import type { ComponentType } from "react";
import { RefreshControl, ScrollView } from "react-native";
import { useQueryClient } from "@tanstack/react-query";

import { EndedBanner, useEmployeeAccess } from "@/features/employee/access";
import { claimKeys } from "@/features/expenses/api";
import { useEmployeeOrg } from "@/features/pay/api";
import { useTheme } from "@/ui";

import { ExpenseClaimsSection } from "./ExpenseClaimsSection";
import { LeaveSection } from "./LeaveSection";
import { leaveKeys } from "./leaveApi";

export interface RequestsSection {
  key: string;
  Component: ComponentType;
}

/** The sections of the Requests tab, in order. */
export const REQUESTS_SECTIONS: readonly RequestsSection[] = [
  { key: "leave", Component: LeaveSection },
  { key: "expenseClaims", Component: ExpenseClaimsSection },
];

export function RequestsTab({
  sections = REQUESTS_SECTIONS,
}: {
  sections?: readonly RequestsSection[];
}) {
  const theme = useTheme();
  const queryClient = useQueryClient();
  const { orgId } = useEmployeeOrg();
  const access = useEmployeeAccess();
  return (
    <ScrollView
      testID="requests-tab"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["5"] }}
      refreshControl={
        <RefreshControl
          refreshing={false}
          onRefresh={() => {
            if (!orgId) return;
            void queryClient.invalidateQueries({ queryKey: leaveKeys.all(orgId) });
            void queryClient.invalidateQueries({ queryKey: claimKeys.all(orgId) });
          }}
        />
      }
    >
      {access.ended ? (
        <EndedBanner access={access} testID="requests-ended" />
      ) : access.loading ? null : (
        sections.map(({ key, Component }) => <Component key={key} />)
      )}
    </ScrollView>
  );
}
