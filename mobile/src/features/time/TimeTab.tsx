// Y-03-T19 / T21: the Time tab — the timer (T20), then the week: previous / next week, the week's
// status (Draft / Submitted / Approved), every day with its entries (project · task, hours,
// status) and the day's total, the week's total, the entries waiting on the phone to be sent,
// "Add time" and "Submit week" (online only, ConfirmSheet). An approved week is read-only (J-02:
// approved time can't change); a submitted entry can't be edited either. `?week=<monday>` opens a
// week (the timesheet reminder's link).
import { useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";

import { ApiError } from "@/api";
import { QueryErrorView } from "@/errors";
import { EndedBanner, useEmployeeAccess } from "@/features/employee/access";
import { useEmployeeOrg } from "@/features/pay/api";
import { addDays, todayIn, useFormat, type IsoDate } from "@/format";
import { useT } from "@/i18n";
import { useOnlineAction } from "@/net";
import { useQueue } from "@/queue";
import { useApi } from "@/shell/api";
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  IconButton,
  ListRow,
  SkeletonList,
  StatusChip,
  Text,
  useSnackbar,
  useTheme,
  type StatusTone,
} from "@/ui";

import {
  hoursText,
  isWeekStart,
  submitWeek,
  timeKeys,
  useWeek,
  weekDays,
  weekStart,
  weekStatus,
  type EntryStatus,
  type TimeEntry,
  type WeekStatus,
} from "./api";
import { TimerCard } from "./TimerCard";
import { TIMESHEET_ENTRY } from "./timesheetJob";

const WEEK_TONE: Readonly<Record<WeekStatus, StatusTone>> = {
  empty: "neutral",
  draft: "neutral",
  submitted: "warning",
  approved: "success",
};

export const ENTRY_TONE: Readonly<Record<EntryStatus, StatusTone>> = {
  draft: "neutral",
  submitted: "warning",
  approved: "success",
  rejected: "danger",
  billed: "info",
};

function EntryRow({ entry, locked }: { entry: TimeEntry; locked: boolean }) {
  const router = useRouter();
  const t = useT("mobileEmployee.time");
  const ts = useT("timesheets.status");
  const editable = entry.can_edit && !locked;
  const title = entry.task ? `${entry.project.code} · ${entry.task.name}` : entry.project.code;
  return (
    <ListRow
      testID={`time-entry-${entry.id}`}
      title={title}
      subtitle={[entry.project.name, entry.notes].filter(Boolean).join(" · ")}
      value={hoursText(entry.minutes)}
      detail={
        <StatusChip
          label={ts(entry.status)}
          tone={ENTRY_TONE[entry.status]}
          testID={`time-entry-status-${entry.id}`}
        />
      }
      accessibilityValueText={t("hoursLabel", {
        hours: Math.floor(entry.minutes / 60),
        minutes: entry.minutes % 60,
      })}
      accessibilityHint={editable ? t("editHint") : undefined}
      onPress={editable ? () => router.push(`/time-entry?id=${entry.id}`) : undefined}
      showChevron={editable}
    />
  );
}

export function TimeTab() {
  const theme = useTheme();
  const t = useT("mobileEmployee.time");
  const params = useLocalSearchParams<{ week?: string }>();
  const router = useRouter();
  const api = useApi();
  const queryClient = useQueryClient();
  const snackbar = useSnackbar();
  const online = useOnlineAction();
  const access = useEmployeeAccess();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const today = todayIn(timeZone);
  const [from, setFrom] = useState<IsoDate>(() =>
    isWeekStart(params.week) ? params.week : weekStart(today),
  );
  // A new ?week= (a reminder opened while the tab is open) moves to that week.
  const [weekParam, setWeekParam] = useState(params.week);
  if (params.week !== weekParam) {
    setWeekParam(params.week);
    if (isWeekStart(params.week)) setFrom(params.week);
  }
  const week = useWeek(from);
  const queue = useQueue();
  const [confirming, setConfirming] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (access.ended) {
    return (
      <ScrollView
        testID="time-tab"
        style={{ backgroundColor: theme.colors.surface.subtle }}
        contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      >
        <EndedBanner access={access} testID="time-ended" />
      </ScrollView>
    );
  }

  const waiting = queue.items.filter(
    (job) => job.type === TIMESHEET_ENTRY && job.orgId === orgId && job.status !== "done",
  );
  const status = weekStatus(week.data);
  const locked = status === "approved";
  const toSubmit = (week.data?.results ?? []).filter(
    (e) => e.status === "draft" || e.status === "rejected",
  );

  const submit = async () => {
    if (!orgId) return;
    setConfirming(false);
    setSubmitting(true);
    setError(null);
    try {
      await submitWeek(api, orgId, from);
      await queryClient.invalidateQueries({ queryKey: timeKeys.all(orgId) });
      snackbar.show({ message: t("submitted") });
    } catch (failure) {
      setError(
        failure instanceof ApiError && failure.message ? failure.message : t("submitFailed"),
      );
    } finally {
      setSubmitting(false);
    }
  };

  let body;
  if (week.isPending) {
    body = (
      <Card testID="week-loading">
        <SkeletonList rows={4} />
      </Card>
    );
  } else if (week.isError && !week.data) {
    body = (
      <QueryErrorView
        compact
        error={week.error}
        org={orgId}
        onRetry={() => void week.refetch()}
        retrying={week.isFetching}
      />
    );
  } else if (week.data) {
    const data = week.data;
    body = (
      <>
        {status === "empty" ? (
          <EmptyState testID="week-empty" icon="clock" title={t("empty")} />
        ) : (
          weekDays(from).map((day) => {
            const entries = data.results.filter((e) => e.date === day);
            const minutes = data.days[day] ?? entries.reduce((sum, e) => sum + e.minutes, 0);
            if (entries.length === 0) return null;
            return (
              <View key={day} testID={`week-day-${day}`} style={{ gap: theme.space["1"] }}>
                <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                  <Text variant="label">{f.date(day, { style: "long" })}</Text>
                  <Text variant="label" testID={`week-day-total-${day}`}>
                    {hoursText(minutes)}
                  </Text>
                </View>
                <Card padded={false}>
                  {entries.map((entry) => (
                    <EntryRow key={entry.id} entry={entry} locked={locked} />
                  ))}
                </Card>
              </View>
            );
          })
        )}
        <Card testID="week-total">
          <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
            <Text variant="bodyStrong">{t("weekTotal")}</Text>
            <Text variant="bodyStrong" testID="week-total-hours">
              {hoursText(data.minutes)}
            </Text>
          </View>
        </Card>
        {locked ? (
          <Text tone="muted" testID="week-locked">
            {t("approvedLocked")}
          </Text>
        ) : status === "submitted" ? (
          <Text tone="muted" testID="week-submitted">
            {t("submittedLocked")}
          </Text>
        ) : null}
        {error ? (
          <Text tone="danger" accessibilityRole="alert" testID="week-error">
            {error}
          </Text>
        ) : null}
        {!locked ? (
          <Button
            label={t("addEntry")}
            icon="plus"
            variant="secondary"
            onPress={() =>
              router.push(
                `/time-entry?date=${from <= today && today <= addDays(from, 6) ? today : from}`,
              )
            }
            testID="time-add"
          />
        ) : null}
        {toSubmit.length > 0 ? (
          <Button
            label={t("submitWeek")}
            onPress={() => setConfirming(true)}
            loading={submitting}
            disabledReason={online.disabledReason}
            testID="week-submit"
          />
        ) : null}
        <ConfirmSheet
          visible={confirming}
          title={t("confirmTitle")}
          rows={[
            { label: t("confirmWeek"), value: f.date(from, { style: "medium" }) },
            { label: t("confirmEntries"), value: String(toSubmit.length) },
            {
              label: t("weekTotal"),
              value: hoursText(toSubmit.reduce((sum, e) => sum + e.minutes, 0)),
              strong: true,
            },
          ]}
          message={t("confirmMessage")}
          confirmLabel={t("submitWeek")}
          onConfirm={online.guard(() => void submit())}
          onCancel={() => setConfirming(false)}
          loading={submitting}
          confirmDisabledReason={online.disabledReason}
          testID="week-confirm"
        />
      </>
    );
  }

  return (
    <ScrollView
      testID="time-tab"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      refreshControl={
        <RefreshControl
          refreshing={false}
          onRefresh={() => {
            if (orgId) void queryClient.invalidateQueries({ queryKey: timeKeys.all(orgId) });
          }}
        />
      }
    >
      <TimerCard />
      <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["2"] }}>
        <IconButton
          icon="chevronLeft"
          accessibilityLabel={t("previousWeek")}
          onPress={() => setFrom(addDays(from, -7))}
          testID="week-previous"
        />
        <View style={{ flex: 1, alignItems: "center" }}>
          <Text variant="subheading" accessibilityRole="header" testID="week-title">
            {t("week", { date: f.date(from, { style: "medium" }) })}
          </Text>
          {week.data ? (
            <StatusChip
              label={t("weekStatus", { status })}
              tone={WEEK_TONE[status]}
              testID="week-status"
            />
          ) : null}
        </View>
        <IconButton
          icon="chevronRight"
          accessibilityLabel={t("nextWeek")}
          onPress={() => setFrom(addDays(from, 7))}
          testID="week-next"
        />
      </View>
      {waiting.length > 0 ? (
        <Card
          tone="subtle"
          testID="time-waiting"
          onPress={() => router.push("/queue")}
          accessibilityLabel={t("waiting", { count: waiting.length })}
        >
          <Text>{t("waiting", { count: waiting.length })}</Text>
        </Card>
      ) : null}
      {body}
    </ScrollView>
  );
}
