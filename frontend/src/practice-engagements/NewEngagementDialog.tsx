"use client";

/**
 * "New engagement" (O-02): a client organisation of the practice and one of its services —
 * `POST /api/v1/practice/engagements`. Created as a draft; it opens on its own page, where
 * lines, dates and the letter are completed.
 */
import { Button, Dialog, INPUT_BASE } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { apiRequest } from "@/auth/client";
import { defineMessages, useFormatMessage } from "@/i18n";
import { loadMyOrganisations } from "@/org/myOrganisations";
import { servicesApi, type Service } from "@/practice-services/api";

import { ENGAGEMENTS_URL, refusal } from "./api";

export const nm = defineMessages({
  open: {
    id: "practice.engagements.new.open",
    defaultMessage: "New engagement",
    description: "Button on the practice's engagements page",
  },
  title: {
    id: "practice.engagements.new.title",
    defaultMessage: "New engagement",
    description: "Dialog title",
  },
  client: {
    id: "practice.engagements.new.client",
    defaultMessage: "Client organisation",
    description: "Field",
  },
  service: {
    id: "practice.engagements.new.service",
    defaultMessage: "Service",
    description: "Field",
  },
  choose: {
    id: "practice.engagements.new.choose",
    defaultMessage: "Choose…",
    description: "Option",
  },
  noServices: {
    id: "practice.engagements.new.noServices",
    defaultMessage: "The practice has no service yet. Add one under Services first.",
    description: "Shown when the service catalogue is empty",
  },
  create: {
    id: "practice.engagements.new.create",
    defaultMessage: "Create draft",
    description: "Button",
  },
  cancel: {
    id: "practice.engagements.new.cancel",
    defaultMessage: "Cancel",
    description: "Button",
  },
  failed: {
    id: "practice.engagements.new.failed",
    defaultMessage: "The engagement wasn't created. Try again.",
    description: "Error",
  },
});

interface Client {
  id: string;
  name: string;
}

export function NewEngagementDialog({
  practice,
  open,
  onOpenChange,
  onCreated,
}: Readonly<{
  practice: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (id: string) => void;
}>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [clients, setClients] = useState<Client[]>([]);
  const [services, setServices] = useState<Service[] | null>(null);
  const [client, setClient] = useState("");
  const [service, setService] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    let live = true;
    setError("");
    void loadMyOrganisations().then(
      (orgs) => {
        if (!live) return;
        setClients(
          orgs
            .filter((org) => org.via_practices.some((via) => via.practice_id === practice))
            .map((org) => ({ id: org.id, name: org.name })),
        );
      },
      () => undefined,
    );
    void servicesApi.list(practice, "false").then((result) => {
      if (live) setServices(result.status === 200 ? result.body.services : []);
    });
    return () => {
      live = false;
    };
  }, [open, practice]);

  const create = async () => {
    setBusy(true);
    setError("");
    const result = await apiRequest<{ id?: string }>(ENGAGEMENTS_URL, {
      method: "POST",
      body: { practice, organisation: client, lines: [{ service, quantity: "1" }] },
    });
    setBusy(false);
    if (result.status === 201 && result.body?.id) {
      onOpenChange(false);
      onCreated(result.body.id);
    } else setError(refusal(result) ?? fm(nm.failed));
  };

  const field = "flex flex-col gap-1 text-sm font-medium text-fg";
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(nm.title)}
      closeLabel={fm(nm.cancel)}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {fm(nm.cancel)}
          </Button>
          <Button
            variant="primary"
            loading={busy}
            disabled={busy || !client || !service}
            onClick={() => void create()}
          >
            {fm(nm.create)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <label htmlFor={`${ids}-client`} className={field}>
          {fm(nm.client)}
          <select
            id={`${ids}-client`}
            className={INPUT_BASE}
            value={client}
            onChange={(event) => setClient(event.target.value)}
          >
            <option value="">{fm(nm.choose)}</option>
            {clients.map((row) => (
              <option key={row.id} value={row.id}>
                {row.name}
              </option>
            ))}
          </select>
        </label>
        <label htmlFor={`${ids}-service`} className={field}>
          {fm(nm.service)}
          <select
            id={`${ids}-service`}
            className={INPUT_BASE}
            value={service}
            onChange={(event) => setService(event.target.value)}
          >
            <option value="">{fm(nm.choose)}</option>
            {(services ?? []).map((row) => (
              <option key={row.id} value={row.id}>
                {row.name}
              </option>
            ))}
          </select>
        </label>
        {services !== null && services.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(nm.noServices)}</p>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm font-medium text-fg-danger">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
