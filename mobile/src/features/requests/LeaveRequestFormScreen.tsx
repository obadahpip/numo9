// Y-03-T11 / T12: "Request time off" (route /leave/new) — type, first and last day with the
// half-day options, the working-days preview from the server (weekends and the provincial
// statutory holidays left out: "Uses 3 of 10 days"), the server's verdicts (not enough balance,
// overlapping request, past dates), a note and an attachment. Sending goes through the send
// queue: with no connection the request is kept on the phone and sent once it is back.
import { useQueryClient } from "@tanstack/react-query";
import { Stack, useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { ScrollView, View } from "react-native";

import { ApiError } from "@/api";
import { QueryErrorView } from "@/errors";
import { useEmployeeOrg } from "@/features/pay/api";
import { todayIn, useFormat, type IsoDate } from "@/format";
import { useLocale, useT } from "@/i18n";
import { useOnline } from "@/net";
import { useApi } from "@/shell/api";
import {
  Button,
  Card,
  DatePicker,
  Picker,
  SkeletonList,
  Switch,
  Text,
  TextField,
  useSnackbar,
  useTheme,
} from "@/ui";

import { attachmentDevice, uploadAttachment, type UploadedDocument } from "./attachments";
import { days, leaveKeys, useLeave, useLeavePreview, type LeavePreview } from "./leaveApi";
import { sendLeaveRequest, setLeaveDraftClient } from "./leaveDraft";

export interface LeaveVerdictMessage {
  code: string;
  tone: "warning" | "danger";
  text: string;
}

/** The preview's verdicts as messages; `blocking` when the server would refuse the request. */
export function useVerdictMessages(preview: LeavePreview | undefined) {
  const te = useT("mobileEmployee.form");
  const tl = useT("leave");
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  if (!preview) return { messages: [] as LeaveVerdictMessage[], blocking: false };
  const messages: LeaveVerdictMessage[] = [];
  if (Number(preview.requested) <= 0) {
    messages.push({ code: "leave.request.no_days", tone: "danger", text: te("noDays") });
  }
  if (preview.verdict === "fix") {
    messages.push({
      code: preview.code,
      tone: "danger",
      text:
        preview.code === "leave.request.negative_limit"
          ? te("negativeLimit", {
              available: days(preview.available),
              limit: days(preview.policy.negative_limit_days),
            })
          : te("insufficient", { available: days(preview.available) }),
    });
  } else if (preview.verdict === "check") {
    messages.push({
      code: "leave.request.negative",
      tone: "warning",
      text: te("belowZero", { after: days(preview.after) }),
    });
  }
  for (const check of preview.checks ?? []) {
    if (check.code === "leave.request.overlap") {
      const first = check.requests?.[0];
      messages.push({
        code: check.code,
        tone: "danger",
        text: first
          ? te("overlap", {
              policy: first.policy,
              start: f.date(first.start_date, { style: "medium" }),
              end: f.date(first.end_date, { style: "medium" }),
              status: tl("status", { status: first.status }),
            })
          : te("overlapAny"),
      });
    } else if (check.code === "leave.request.past_dated") {
      messages.push({ code: check.code, tone: "warning", text: te("pastDated") });
    }
  }
  return { messages, blocking: messages.some((m) => m.tone === "danger") };
}

function DateField({
  label,
  value,
  onChange,
  today,
  min,
  testID,
}: {
  label: string;
  value: IsoDate | null;
  onChange: (date: IsoDate) => void;
  today: IsoDate;
  min?: IsoDate;
  testID: string;
}) {
  const te = useT("mobileEmployee.form");
  const { timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const [open, setOpen] = useState(false);
  return (
    <View>
      <Button
        label={
          value ? `${label}: ${f.date(value, { style: "long" })}` : `${label}: ${te("chooseDate")}`
        }
        variant="secondary"
        icon="calendar"
        onPress={() => setOpen(true)}
        testID={testID}
      />
      <DatePicker
        visible={open}
        value={value}
        today={today}
        min={min}
        title={label}
        onChange={(date) => {
          onChange(date);
          setOpen(false);
        }}
        onClose={() => setOpen(false)}
        testID={`${testID}-picker`}
      />
    </View>
  );
}

export function LeaveRequestFormScreen() {
  const theme = useTheme();
  const ts = useT("selfService.leave");
  const te = useT("mobileEmployee.form");
  const tl = useT("leave");
  const locale = useLocale();
  const router = useRouter();
  const api = useApi();
  const queryClient = useQueryClient();
  const snackbar = useSnackbar();
  const online = useOnline();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const today = todayIn(timeZone);
  const leave = useLeave();

  const [policy, setPolicy] = useState<string | null>(null);
  const [start, setStart] = useState<IsoDate | null>(null);
  const [end, setEnd] = useState<IsoDate | null>(null);
  const [afternoon, setAfternoon] = useState(false);
  const [morning, setMorning] = useState(false);
  const [note, setNote] = useState("");
  const [attachment, setAttachment] = useState<UploadedDocument | null>(null);
  const [uploading, setUploading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => setLeaveDraftClient(() => api), [api]);

  const policies = useMemo(
    () => (leave.data?.policies ?? []).filter((p) => (p as { active?: boolean }).active !== false),
    [leave.data],
  );
  const chosen = policies.find((p) => p.id === policy) ?? null;
  const last = end && start && end < start ? start : end;
  const input =
    policy && start && last
      ? {
          policy,
          start_date: start,
          end_date: last,
          starts_afternoon: afternoon,
          ends_morning: morning,
        }
      : null;
  const preview = useLeavePreview(input);
  const { messages, blocking } = useVerdictMessages(input ? preview.data : undefined);

  if (leave.isPending) {
    return (
      <View testID="leave-form-loading" style={{ padding: theme.space["4"] }}>
        <Card>
          <SkeletonList rows={4} />
        </Card>
      </View>
    );
  }
  if (leave.isError && !leave.data) {
    return (
      <QueryErrorView
        error={leave.error}
        org={orgId}
        onRetry={() => void leave.refetch()}
        retrying={leave.isFetching}
      />
    );
  }

  const attach = async () => {
    if (!orgId) return;
    setError(null);
    try {
      const file = await attachmentDevice().pick();
      if (!file) return;
      setUploading(true);
      setAttachment(await uploadAttachment(api, orgId, file));
    } catch (failure) {
      setError(
        failure instanceof ApiError && failure.message ? failure.message : te("uploadFailed"),
      );
    } finally {
      setUploading(false);
    }
  };

  const send = async () => {
    if (!orgId || !input) return;
    setError(null);
    setSending(true);
    const description = te("queueDescription", {
      policy: chosen?.name ?? "",
      start: f.date(input.start_date, { style: "medium" }),
      end: f.date(input.end_date, { style: "medium" }),
    });
    try {
      const outcome = await sendLeaveRequest(
        orgId,
        { ...input, note: note.trim(), attachments: attachment ? [attachment.id] : [] },
        description,
      );
      if (outcome.kind === "refused") {
        setError(outcome.error.message ?? te("sendFailed"));
        return;
      }
      void queryClient.invalidateQueries({ queryKey: leaveKeys.all(orgId) });
      snackbar.show({ message: outcome.kind === "sent" ? ts("filed") : te("queued") });
      if (router.canGoBack()) router.back();
      else router.replace("/requests");
    } finally {
      setSending(false);
    }
  };

  const p = input ? preview.data : undefined;
  const requested = p ? days(p.requested) : 0;
  return (
    <ScrollView
      testID="leave-form"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
      keyboardShouldPersistTaps="handled"
    >
      <Stack.Screen options={{ title: ts("request") }} />
      {policies.length === 0 ? (
        <Text tone="muted">{ts("noPolicy")}</Text>
      ) : (
        <Picker
          label={tl("request.type")}
          placeholder={tl("request.chooseType")}
          value={policy}
          onChange={setPolicy}
          options={policies.map((item) => ({
            value: item.id,
            label: item.name,
            description: tl("type", { type: item.leave_type }),
          }))}
          testID="leave-type"
        />
      )}
      <DateField
        label={te("firstDay")}
        value={start}
        onChange={(date) => {
          setStart(date);
          if (!end || end < date) setEnd(date);
        }}
        today={today}
        testID="leave-start"
      />
      <DateField
        label={te("lastDay")}
        value={last}
        onChange={setEnd}
        today={today}
        min={start ?? undefined}
        testID="leave-end"
      />
      <Switch
        label={tl("request.afternoon")}
        value={afternoon}
        onValueChange={setAfternoon}
        testID="leave-afternoon"
      />
      {start && last && start !== last ? (
        <Switch
          label={tl("request.morning")}
          value={morning}
          onValueChange={setMorning}
          testID="leave-morning"
        />
      ) : null}
      {input ? (
        <Card testID="leave-preview" accessibilityLabel={undefined}>
          {preview.isPending ? (
            <SkeletonList rows={2} />
          ) : preview.isError && !p ? (
            <QueryErrorView compact error={preview.error} onRetry={() => void preview.refetch()} />
          ) : p ? (
            <View style={{ gap: theme.space["1"] }}>
              <Text
                variant="bodyStrong"
                testID="leave-preview-uses"
                accessibilityLiveRegion="polite"
              >
                {p.available !== null && chosen?.has_balance !== false
                  ? te("usesOf", { requested, available: days(p.available) })
                  : te("uses", { requested })}
              </Text>
              {p.after !== null && p.verdict === "ok" && chosen?.has_balance !== false ? (
                <Text tone="muted" testID="leave-preview-after">
                  {te("after", { after: days(p.after) })}
                </Text>
              ) : null}
              {p.weekend_days > 0 ? (
                <Text variant="caption" tone="muted">
                  {te("weekends", { count: p.weekend_days })}
                </Text>
              ) : null}
              {p.holidays.map((h) => (
                <Text
                  key={h.date}
                  variant="caption"
                  tone="muted"
                  testID={`leave-holiday-${h.date}`}
                >
                  {tl("inbox.holidayFlag", {
                    name: locale === "fr-CA" && h.name_fr ? h.name_fr : h.name,
                    date: f.date(h.date, { style: "medium" }),
                  })}
                </Text>
              ))}
              {p.approver ? (
                <Text variant="caption" tone="muted">
                  {p.approver.kind === "manager" && p.approver.name
                    ? te("goesTo", { name: p.approver.name })
                    : te("goesToHr")}
                </Text>
              ) : null}
            </View>
          ) : null}
        </Card>
      ) : null}
      {messages.map((m) => (
        <Card key={m.code} tone="subtle" testID={`leave-verdict-${m.code}`}>
          <Text tone={m.tone} accessibilityRole="alert">
            {m.text}
          </Text>
        </Card>
      ))}
      <TextField
        label={te("note")}
        optional
        value={note}
        onChangeText={setNote}
        maxLength={500}
        multiline
        testID="leave-note"
      />
      {attachment ? (
        <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["2"] }}>
          <Text style={{ flex: 1 }} testID="leave-attachment-name">
            {attachment.name}
          </Text>
          <Button
            label={te("removeAttachment")}
            variant="ghost"
            fullWidth={false}
            onPress={() => setAttachment(null)}
            testID="leave-attachment-remove"
          />
        </View>
      ) : (
        <Button
          label={te("attach")}
          variant="secondary"
          icon="plus"
          onPress={() => void attach()}
          loading={uploading}
          disabledReason={online ? undefined : te("attachNeedsConnection")}
          testID="leave-attach"
        />
      )}
      {error ? (
        <Text tone="danger" accessibilityRole="alert" testID="leave-form-error">
          {error}
        </Text>
      ) : null}
      <Button
        label={te("send")}
        onPress={() => void send()}
        loading={sending}
        disabled={!input || blocking || uploading || (online && preview.isPending)}
        testID="leave-send"
      />
    </ScrollView>
  );
}
