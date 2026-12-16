// Y-03-T22: your profile (route /profile, from the header avatar's sheet) — name, employee number,
// position, department and manager (your primary assignment today), work email / phone, direct
// deposit masked to its last three digits (•••123, the server's mask), TD1 status for this year,
// the emergency contact. View only: changes are made in self-service on the web.
//
// The SIN is NEVER shown: GET /api/v1/me/employee/profile doesn't send it (backend
// mobile_profile), and `sanitizeProfile` drops any SIN-like field the response might carry before
// it reaches the cache or the screen. The profile is kept off the on-disk cache
// (`meta.persist: false`) and the screen blocks screenshots / recording.
import { useQuery } from "@tanstack/react-query";
import { Stack } from "expo-router";
import { ScrollView, View } from "react-native";

import { unwrap, type ApiClient, type Schema } from "@/api";
import { QueryErrorView } from "@/errors";
import { useEmployeeOrg } from "@/features/pay/api";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useScreenCaptureBlock } from "@/privacy";
import { orgKey, staleTimeFor, userKey } from "@/query";
import { useApi } from "@/shell/api";
import { Card, ListRow, SkeletonList, Text, useTheme } from "@/ui";

export type EmployeeProfile = Schema<"MobileEmployeeProfile">;

interface Td1Form {
  id: string;
  jurisdiction: string;
  tax_year: number;
  claim_code?: string | number | null;
}

/** Keys that could carry a SIN — never kept, whatever the server sends. */
const SIN_KEY = /^(sin|social_insurance(_number)?|sin_.*|.*_sin)$/i;
/** A SIN written anywhere: 9 digits, grouped or not. */
const SIN_TEXT = /\b\d{3}[ -]?\d{3}[ -]?\d{3}\b/;

function strip(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(strip);
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [key, inner] of Object.entries(value)) {
      if (SIN_KEY.test(key)) continue;
      out[key] = strip(inner);
    }
    return out;
  }
  if (typeof value === "string" && SIN_TEXT.test(value)) return value.replace(SIN_TEXT, "•••");
  return value;
}

/** The profile without any SIN-like field or value (defence in depth: the server sends none). */
export function sanitizeProfile(body: unknown): EmployeeProfile {
  return strip(body) as EmployeeProfile;
}

export const profileKey = (org: string) => orgKey(org, "me", "employee", "profile");

export async function fetchProfile(api: ApiClient, org: string): Promise<EmployeeProfile> {
  const body = await unwrap(
    api.GET("/api/v1/me/employee/profile", { params: { header: { "X-Numo9-Org": org } } }),
  );
  return sanitizeProfile(body);
}

export function useProfile() {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId ? profileKey(orgId) : userKey("me", "employee", "profile", "none"),
    queryFn: () => fetchProfile(api, orgId as string),
    enabled: !!orgId,
    staleTime: staleTimeFor("profile"),
    meta: { persist: false },
  });
}

function Field({ label, value, testID }: { label: string; value: string; testID: string }) {
  return <ListRow title={label} value={value} testID={testID} showChevron={false} />;
}

export function ProfileScreen() {
  const theme = useTheme();
  const t = useT("mobileEmployee.profile");
  const tp = useT("selfService.profile");
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const profile = useProfile();
  useScreenCaptureBlock();

  if (profile.isPending) {
    return (
      <View testID="profile-loading" style={{ padding: theme.space["4"] }}>
        <Card>
          <SkeletonList rows={5} />
        </Card>
      </View>
    );
  }
  if (profile.isError || !profile.data) {
    return (
      <QueryErrorView
        testID="profile-error"
        error={profile.error}
        org={orgId}
        onRetry={() => void profile.refetch()}
        retrying={profile.isFetching}
      />
    );
  }
  const p = profile.data;
  const none = t("notSet");
  const deposit = p.direct_deposit;
  const td1 = p.td1 as { tax_year?: number; forms?: Td1Form[] };
  const forms = td1.forms ?? [];
  const year = td1.tax_year ?? new Date().getFullYear();
  const emergency = p.emergency_contact ?? {};

  return (
    <ScrollView
      testID="profile-screen"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Stack.Screen options={{ title: t("title") }} />
      <View>
        <Text variant="title" accessibilityRole="header" testID="profile-name">
          {p.name}
        </Text>
        {p.employee_number ? (
          <Text tone="muted">{t("employeeNumber", { number: p.employee_number })}</Text>
        ) : null}
      </View>
      <Card padded={false} testID="profile-job">
        <Field label={t("position")} value={p.position || none} testID="profile-position" />
        <Field label={t("department")} value={p.department || none} testID="profile-department" />
        <Field label={t("manager")} value={p.manager || none} testID="profile-manager" />
        {p.hire_date ? (
          <Field
            label={t("hired")}
            value={f.date(p.hire_date, { style: "medium" })}
            testID="profile-hired"
          />
        ) : null}
        <Field label={t("email")} value={p.email || none} testID="profile-email" />
        <Field label={t("phone")} value={p.phone || none} testID="profile-phone" />
      </Card>
      <Text variant="subheading" accessibilityRole="header">
        {tp("deposit")}
      </Text>
      <Card testID="profile-deposit">
        {deposit?.account ? (
          <>
            <Text
              variant="bodyStrong"
              testID="profile-bank"
              accessibilityLabel={t("bankLabel", {
                digits: deposit.account.replace(/\D/g, "").split("").join(" "),
              })}
            >
              {deposit.account}
            </Text>
            <Text tone="muted">{tp("depositStatus", { status: deposit.status })}</Text>
            {deposit.pending ? (
              <Text tone="muted" testID="profile-bank-pending">
                {t("bankPending", { account: deposit.pending })}
              </Text>
            ) : null}
          </>
        ) : (
          <Text tone="muted">{tp("depositNone")}</Text>
        )}
      </Card>
      <Text variant="subheading" accessibilityRole="header">
        {t("td1")}
      </Text>
      <Card testID="profile-td1">
        {forms.length === 0 ? (
          <Text>{t("td1None", { year })}</Text>
        ) : (
          forms.map((form) => (
            <Text key={form.id} testID={`profile-td1-${form.jurisdiction}`}>
              {form.jurisdiction.toUpperCase() === "FED"
                ? t("td1Federal", { year: form.tax_year })
                : t("td1Provincial", { province: form.jurisdiction, year: form.tax_year })}
            </Text>
          ))
        )}
      </Card>
      <Text variant="subheading" accessibilityRole="header">
        {tp("emergency")}
      </Text>
      <Card testID="profile-emergency">
        {emergency.name ? (
          <View style={{ gap: theme.space["1"] }}>
            <Text variant="bodyStrong">{emergency.name}</Text>
            {emergency.relationship ? <Text tone="muted">{emergency.relationship}</Text> : null}
            {emergency.phone ? <Text>{emergency.phone}</Text> : null}
          </View>
        ) : (
          <Text tone="muted">{t("emergencyNone")}</Text>
        )}
      </Card>
      <Text variant="caption" tone="muted" testID="profile-sin-note">
        {t("sinNote")}
      </Text>
      <Text variant="caption" tone="muted">
        {t("changeOnWeb")}
      </Text>
    </ScrollView>
  );
}
