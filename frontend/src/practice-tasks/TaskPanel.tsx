"use client";

import { Button, Dialog, INPUT_BASE } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  refusal,
  TASK_PRIORITIES,
  TASK_STATUSES,
  tasksApi,
  type Assignee,
  type ChecklistItem,
  type Task,
  type TaskPriority,
  type TaskStatus,
} from "./api";
import { m } from "./messages";
import { organisationName, priorityText, SourceChip, statusText } from "./TaskBits";

/**
 * Task panel (O-06-T08, wireframe o06-653): status, priority, assignee (only people who can access
 * the client — `GET tasks/assignees`), due date with the client's time zone, source link (or its
 * snapshot label when the source was deleted), checklist and description; Save sends the changes,
 * Mark done / Reopen moves it. A refusal from the server is shown as it says.
 */
export function TaskPanel({
  practice,
  task,
  onClose,
  onChanged,
}: {
  practice: string;
  task: Task;
  onClose: () => void;
  onChanged: () => void;
}) {
  const t = useFormatMessage();
  const ids = {
    status: useId(),
    priority: useId(),
    assignee: useId(),
    due: useId(),
    item: useId(),
    text: useId(),
  };
  const [status, setStatus] = useState<TaskStatus>(task.status);
  const [priority, setPriority] = useState<TaskPriority>(task.priority);
  const [assignee, setAssignee] = useState<string>(task.assignee?.id ?? "");
  const [due, setDue] = useState(task.due_date ?? "");
  const [description, setDescription] = useState(task.description);
  const [checklist, setChecklist] = useState<ChecklistItem[]>(task.checklist);
  const [item, setItem] = useState("");
  const [people, setPeople] = useState<Assignee[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    void tasksApi.assignees(practice, task.organisation?.id).then((result) => {
      if (result.status === 200 && Array.isArray(result.body.assignees))
        setPeople(result.body.assignees);
    });
  }, [practice, task.organisation?.id]);

  const send = async (body: Parameters<typeof tasksApi.update>[2]) => {
    setError("");
    const result = await tasksApi.update(practice, task.id, body);
    if (result.status === 200) {
      onChanged();
      onClose();
    } else setError(refusal(result) ?? t(m.failed));
  };

  const save = () =>
    send({
      status,
      priority,
      due_date: due || null,
      description,
      checklist,
      ...(assignee !== (task.assignee?.id ?? "") ? { assignee: assignee || null } : {}),
    });

  const done = checklist.filter((entry) => entry.done).length;
  const label = "flex flex-col gap-1 text-sm font-semibold text-fg";
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={task.title}
      closeLabel={t(m.close)}
      footer={
        <>
          <Button
            variant="secondary"
            onClick={() => void send({ status: task.status === "done" ? "todo" : "done" })}
          >
            {t(task.status === "done" ? m.reopen : m.markDone)}
          </Button>
          <Button variant="primary" onClick={() => void save()}>
            {t(m.panelSave)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3" data-task-panel={task.id}>
        <p className="text-sm text-fg-muted">{organisationName(t, task)}</p>
        {error ? (
          <p role="alert" className="text-sm font-medium text-fg-danger">
            {error}
          </p>
        ) : null}
        <div className="grid grid-cols-2 gap-3">
          <label className={label} htmlFor={ids.status}>
            {t(m.panelStatus)}
            <select
              id={ids.status}
              className={`${INPUT_BASE} border-border`}
              value={status}
              onChange={(event) => setStatus(event.target.value as TaskStatus)}
            >
              {TASK_STATUSES.map((value) => (
                <option key={value} value={value}>
                  {statusText(t, value)}
                </option>
              ))}
            </select>
          </label>
          <label className={label} htmlFor={ids.priority}>
            {t(m.panelPriority)}
            <select
              id={ids.priority}
              className={`${INPUT_BASE} border-border`}
              value={priority}
              onChange={(event) => setPriority(event.target.value as TaskPriority)}
            >
              {TASK_PRIORITIES.map((value) => (
                <option key={value} value={value}>
                  {priorityText(t, value)}
                </option>
              ))}
            </select>
          </label>
          <label className={label} htmlFor={ids.assignee}>
            {t(m.panelAssignee)}
            <select
              id={ids.assignee}
              className={`${INPUT_BASE} border-border`}
              value={assignee}
              aria-describedby={`${ids.assignee}-hint`}
              onChange={(event) => setAssignee(event.target.value)}
            >
              <option value="">{t(m.unassigned)}</option>
              {people.map((person) => (
                <option key={person.id} value={person.id}>
                  {person.name}
                </option>
              ))}
            </select>
            <span id={`${ids.assignee}-hint`} className="text-xs font-normal text-fg-muted">
              {t(m.panelAssigneeHint)}
            </span>
          </label>
          <label className={label} htmlFor={ids.due}>
            {t(m.panelDue)}
            <input
              id={ids.due}
              type="date"
              className={`${INPUT_BASE} border-border`}
              value={due}
              aria-describedby={`${ids.due}-zone`}
              onChange={(event) => setDue(event.target.value)}
            />
            <span id={`${ids.due}-zone`} className="text-xs font-normal text-fg-muted">
              {t(m.panelTimeZone, { zone: task.time_zone })}
            </span>
          </label>
        </div>
        <div className="flex items-center gap-2 text-sm">
          <span className="font-semibold text-fg">{t(m.panelSource)}</span>
          <SourceChip task={task} t={t} />
        </div>
        <fieldset className="flex flex-col gap-1">
          <legend className="text-sm font-semibold text-fg">
            {t(m.panelChecklist, { done, total: checklist.length })}
          </legend>
          {checklist.map((entry, index) => (
            <label key={`${entry.label}-${index}`} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={entry.done}
                onChange={() =>
                  setChecklist((rows) =>
                    rows.map((row, at) => (at === index ? { ...row, done: !row.done } : row)),
                  )
                }
              />
              {entry.label}
            </label>
          ))}
          <div className="flex items-end gap-2">
            <label className={label} htmlFor={ids.item}>
              {t(m.panelAddItem)}
              <input
                id={ids.item}
                className={`${INPUT_BASE} border-border`}
                value={item}
                onChange={(event) => setItem(event.target.value)}
              />
            </label>
            <Button
              variant="secondary"
              disabled={!item.trim()}
              onClick={() => {
                setChecklist((rows) => [...rows, { label: item.trim(), done: false }]);
                setItem("");
              }}
            >
              {t(m.panelAdd)}
            </Button>
          </div>
        </fieldset>
        <label className={label} htmlFor={ids.text}>
          {t(m.panelDescription)}
          <textarea
            id={ids.text}
            className={`${INPUT_BASE} min-h-20 border-border`}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </label>
      </div>
    </Dialog>
  );
}
