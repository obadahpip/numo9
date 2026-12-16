// Y-03-T21: add / edit / delete a time entry (route /time-entry; ?id=<entry> edits, ?date= sets
// the day of a new one): project, task, day, hours ("7.5", "7:30", "7h30" — the server reads
// them), notes. Saving and deleting go through the send queue ("timesheet-entry"): with no
// connection the change is kept on the phone and sent once — never twice — when it is back.
import { useQueryClient } from "@tanstack/react-query";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useProjects } from "@/features/expenses/api";
import { useEmployeeOrg } from "@/features/pay/api";
import { isIsoDate, todayIn, useFormat, type IsoDate } from "@/format";
import { useT } from "@/i18n";
import { useApi } from "@/shell/api";
import {
  Button,
  Card,
  DatePicker,
  Picker,
  SkeletonList,
  Text,
  TextField,
  useSnackbar,
  useTheme,
} from "@/ui";

import { hoursText, timeKeys, useEntry } from "./api";
import { sendTimesheetJob, setTimesheetClient, type TimesheetJobPayload } from "./timesheetJob";

/** "7.5", "7:30", "7h30", "45m"… — the server reads them (numo9.timesheets.duration); the app
 * only refuses what can't be a duration, so a typo isn't queued while offline. */
const DURATION = /^\d[\d.,:hm ]*$/i;

export function validDuration(text: string): boolean {
  return DURATION.test(text.trim());
}

export function TimeEntryScreen() {
  const theme = useTheme();
  const t = useT("mobileEmployee.time.entry");
  const params = useLocalSearchParams<{ id?: string; date?: string }>();
  const id = params.id ?? null;
  const router = useRouter();
  const api = useApi();
  const queryClient = useQueryClient();
  const snackbar = useSnackbar();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const today = todayIn(timeZone);
  const projects = useProjects();
  const entry = useEntry(id);

  const [project, setProject] = useState<string | null>(null);
  const [task, setTask] = useState<string | null>(null);
  const [date, setDate] = useState<IsoDate>(
    params.date && isIsoDate(params.date) ? params.date : today,
  );
  const [duration, setDuration] = useState("");
  const [notes, setNotes] = useState("");
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const loaded = useRef(false);

  useEffect(() => setTimesheetClient(() => api), [api]);
  useEffect(() => {
    if (!id || loaded.current || !entry.data) return;
    loaded.current = true;
    setProject(entry.data.project.id);
    setTask(entry.data.task?.id ?? null);
    setDate(entry.data.date as IsoDate);
    setDuration(hoursText(entry.data.minutes));
    setNotes(entry.data.notes);
  }, [id, entry.data]);

  if ((id && entry.isPending) || projects.isPending) {
    return (
      <View testID="time-entry-loading" style={{ padding: theme.space["4"] }}>
        <Card>
          <SkeletonList rows={4} />
        </Card>
      </View>
    );
  }
  if (id && entry.isError && !entry.data) {
    return (
      <QueryErrorView
        error={entry.error}
        org={orgId}
        onRetry={() => void entry.refetch()}
        retrying={entry.isFetching}
      />
    );
  }
  const options = projects.data?.projects ?? [];
  const chosen = options.find((p) => p.id === project) ?? null;
  const readOnly = !!entry.data && !entry.data.can_edit;

  const run = async (job: TimesheetJobPayload, description: string, message: string) => {
    if (!orgId) return;
    setBusy(true);
    setError(null);
    try {
      const outcome = await sendTimesheetJob(orgId, job, description);
      if (outcome.kind === "refused") {
        setError(outcome.error.message ?? t("failed"));
        return;
      }
      void queryClient.invalidateQueries({ queryKey: timeKeys.all(orgId) });
      snackbar.show({ message: outcome.kind === "sent" ? message : t("queued") });
      if (router.canGoBack()) router.back();
      else router.replace("/time");
    } finally {
      setBusy(false);
    }
  };

  const save = () => {
    if (!chosen) {
      setError(t("needsProject"));
      return;
    }
    if (!validDuration(duration)) {
      setError(t("durationInvalid"));
      return;
    }
    const body = {
      project: chosen.id,
      task,
      date,
      duration: duration.trim(),
      notes: notes.trim(),
    };
    const description = t("queueDescription", {
      project: chosen.code,
      date: f.date(date, { style: "medium" }),
    });
    void run(
      id ? { op: "update", id, entry: body } : { op: "create", entry: body },
      description,
      t("saved"),
    );
  };

  const remove = () => {
    if (!id || !entry.data) return;
    void run(
      { op: "delete", id },
      t("queueDeleteDescription", {
        project: entry.data.project.code,
        date: f.date(entry.data.date, { style: "medium" }),
      }),
      t("deleted"),
    );
  };

  return (
    <ScrollView
      testID="time-entry-form"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      keyboardShouldPersistTaps="handled"
    >
      <Stack.Screen options={{ title: id ? t("titleEdit") : t("titleNew") }} />
      {readOnly ? (
        <Text tone="muted" testID="time-entry-readonly">
          {t("readOnly")}
        </Text>
      ) : null}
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
        disabled={readOnly}
        testID="time-entry-project"
      />
      {chosen && chosen.tasks.length > 0 ? (
        <Picker
          label={t("task")}
          placeholder={t("noTask")}
          value={task}
          onChange={setTask}
          options={chosen.tasks.map((row) => ({ value: row.id, label: row.name }))}
          disabled={readOnly}
          testID="time-entry-task"
        />
      ) : null}
      <View>
        <Button
          label={`${t("date")}: ${f.date(date, { style: "long" })}`}
          variant="secondary"
          icon="calendar"
          onPress={() => setPicking(true)}
          disabled={readOnly}
          testID="time-entry-date"
        />
        <DatePicker
          visible={picking}
          value={date}
          today={today}
          title={t("date")}
          onChange={(day) => {
            setDate(day);
            setPicking(false);
          }}
          onClose={() => setPicking(false)}
          testID="time-entry-date-picker"
        />
      </View>
      <TextField
        label={t("duration")}
        hint={t("durationHint")}
        value={duration}
        onChangeText={setDuration}
        keyboardType="numbers-and-punctuation"
        maxLength={8}
        disabled={readOnly}
        testID="time-entry-duration"
      />
      <TextField
        label={t("notes")}
        optional
        value={notes}
        onChangeText={setNotes}
        maxLength={2000}
        multiline
        disabled={readOnly}
        testID="time-entry-notes"
      />
      {error ? (
        <Text tone="danger" accessibilityRole="alert" testID="time-entry-error">
          {error}
        </Text>
      ) : null}
      {!readOnly ? (
        <>
          <Button label={t("save")} onPress={save} loading={busy} testID="time-entry-save" />
          {id ? (
            <Button
              label={t("delete")}
              variant="destructive"
              onPress={remove}
              disabled={busy}
              testID="time-entry-delete"
            />
          ) : null}
        </>
      ) : null}
    </ScrollView>
  );
}
