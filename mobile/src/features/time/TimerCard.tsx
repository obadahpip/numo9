// Y-03-T20: the timer card — on the employee Home (HomeTimerCard) and at the top of the Time tab.
// Not running: choose a project (and task) → "Start timer". Running: the project, the elapsed
// time computed from the stored start timestamp (ticks every second; correct after the app was
// killed or the phone restarted), "Stop" → the time is recorded as an entry of the start day
// through the send queue. Hidden when the organisation has no project or the employment ended.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { View } from "react-native";

import { useEmployeeAccess } from "@/features/employee/access";
import { useProjects } from "@/features/expenses/api";
import { useEmployeeOrg } from "@/features/pay/api";
import { isoDateIn, useFormat } from "@/format";
import { useT } from "@/i18n";
import { useApi } from "@/shell/api";
import { Button, Card, Picker, Text, useSnackbar, useTheme } from "@/ui";

import { hoursText, timeKeys } from "./api";
import {
  clockText,
  elapsedMs,
  recordedMinutes,
  useRunningTimer,
  useTimerStore,
  type RunningTimer,
} from "./timer";
import { hideTimerNotification, showTimerNotification } from "./timerNotification";
import { sendTimesheetJob, setTimesheetClient } from "./timesheetJob";

/** The clock, re-read every `ms` while `active` (the elapsed time ticks). */
export function useNow(active: boolean, ms = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(timer);
  }, [active, ms]);
  // (a timer started after the last read shows 0:00:00 until the next tick: elapsed is ≥ 0)
  return now;
}

export function TimerCard({ testID = "timer-card" }: { testID?: string }) {
  const theme = useTheme();
  const t = useT("mobileEmployee.timer");
  const api = useApi();
  const queryClient = useQueryClient();
  const snackbar = useSnackbar();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const access = useEmployeeAccess();
  const timesheets = access.sections.timesheets !== false && !access.ended;
  const projects = useProjects(timesheets);
  const running = useRunningTimer(orgId);
  const now = useNow(!!running);
  const [project, setProject] = useState<string | null>(null);
  const [task, setTask] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => setTimesheetClient(() => api), [api]);

  if (!orgId || !timesheets || access.loading) return null;
  const options = projects.data?.projects ?? [];
  if (!running && options.length === 0) return null;
  const chosen = options.find((p) => p.id === project) ?? null;

  const start = () => {
    if (!chosen) return;
    const taskRow = chosen.tasks.find((row) => row.id === task) ?? null;
    const label = `${chosen.code} · ${chosen.name}`;
    const timer = useTimerStore.getState().start({
      orgId,
      projectId: chosen.id,
      projectLabel: label,
      taskId: taskRow?.id ?? null,
      taskName: taskRow?.name ?? null,
    });
    void showTimerNotification(
      t("notificationTitle"),
      t("notificationBody", { project: label, time: f.time(new Date(timer.startedAt)) }),
    );
  };

  const stop = async (timer: RunningTimer) => {
    setBusy(true);
    const minutes = recordedMinutes(elapsedMs(timer));
    const date = isoDateIn(new Date(timer.startedAt), timeZone);
    useTimerStore.getState().clear(timer.orgId);
    void hideTimerNotification();
    try {
      const outcome = await sendTimesheetJob(
        timer.orgId,
        {
          op: "create",
          entry: {
            project: timer.projectId,
            task: timer.taskId,
            date,
            minutes,
            notes: "",
          },
        },
        t("queueDescription", { project: timer.projectLabel, duration: hoursText(minutes) }),
      );
      void queryClient.invalidateQueries({ queryKey: timeKeys.all(timer.orgId) });
      if (outcome.kind === "refused") {
        snackbar.show({ message: outcome.error.message ?? t("stopFailed") });
      } else {
        snackbar.show({
          message:
            outcome.kind === "sent"
              ? t("recorded", { duration: hoursText(minutes), project: timer.projectLabel })
              : t("queued"),
        });
      }
    } finally {
      setBusy(false);
    }
  };

  if (running) {
    const elapsed = elapsedMs(running, now);
    const hours = Math.floor(elapsed / 3_600_000);
    const minutes = Math.floor((elapsed % 3_600_000) / 60_000);
    return (
      <Card testID={testID} tone="accent">
        <Text variant="subheading" accessibilityRole="header">
          {t("title")}
        </Text>
        <Text testID={`${testID}-project`}>
          {running.taskName
            ? `${running.projectLabel} · ${running.taskName}`
            : running.projectLabel}
        </Text>
        <Text
          variant="title"
          testID={`${testID}-elapsed`}
          accessibilityLabel={t("elapsedLabel", { hours, minutes })}
        >
          {clockText(elapsed)}
        </Text>
        <Text variant="caption" tone="muted">
          {t("since", { time: f.time(new Date(running.startedAt)) })}
        </Text>
        <Button
          label={t("stop")}
          variant="destructive"
          onPress={() => void stop(running)}
          loading={busy}
          testID={`${testID}-stop`}
        />
      </Card>
    );
  }

  return (
    <Card testID={testID}>
      <View style={{ gap: theme.space["3"] }}>
        <Text variant="subheading" accessibilityRole="header">
          {t("title")}
        </Text>
        <Picker
          label={t("project")}
          placeholder={t("chooseProject")}
          value={project}
          onChange={(value) => {
            setProject(value);
            setTask(null);
          }}
          options={options.map((p) => ({
            value: p.id,
            label: `${p.code} · ${p.name}`,
            description: p.customer ?? undefined,
            keywords: [p.code],
          }))}
          testID={`${testID}-project-picker`}
        />
        {chosen && chosen.tasks.length > 0 ? (
          <Picker
            label={t("task")}
            placeholder={t("noTask")}
            value={task}
            onChange={setTask}
            options={chosen.tasks.map((row) => ({ value: row.id, label: row.name }))}
            testID={`${testID}-task-picker`}
          />
        ) : null}
        <Button
          label={t("start")}
          icon="clock"
          onPress={start}
          disabled={!chosen}
          testID={`${testID}-start`}
        />
      </View>
    </Card>
  );
}
