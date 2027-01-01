"use client";

/** A contact's page: Details (B-01-T15 form and the contact's attachments, A-06-T13), Activity (B-02-T10), Statements (B-02-T11) and, for
 * suppliers, Supplier statements reconciliation (B-02-T12). `?tab=statements` opens a tab (the
 * aging report's statement link, K-03-T07). */
import { Skeleton, Tabs } from "@numo9/ui";
import { useEffect, useState } from "react";

import { AttachmentsPanel } from "@/files/AttachmentsPanel";
import { useFormatMessage } from "@/i18n";

import { ActivityTab } from "./ActivityTab";
import { ContactForm, ContactHeader } from "./ContactForm";
import { contactsApi, type ContactDetail } from "./api";
import { ReconciliationTab } from "./ReconciliationTab";
import { StatementsTab } from "./StatementsTab";
import { tm } from "./tabMessages";

const TABS = ["details", "activity", "statements", "reconciliation"];

export function ContactPage({ org, id }: { org: string; id: string }) {
  const fm = useFormatMessage();
  const [tab, setTab] = useState("details");
  const [contact, setContact] = useState<ContactDetail | null>(null);
  useEffect(() => {
    const asked = new URLSearchParams(window.location.search).get("tab");
    if (asked && TABS.includes(asked)) setTab(asked);
  }, []);
  // The form tells the contact while it is open; another tab asks for it, for the title.
  const ask = tab !== "details" && !contact;
  useEffect(() => {
    if (!ask) return;
    void contactsApi.get(org, id).then((result) => {
      if (result.status === 200) setContact(result.body);
    });
  }, [ask, org, id]);
  return (
    <div className="flex flex-col gap-3">
      {contact ? (
        <ContactHeader org={org} contact={contact} />
      ) : (
        <Skeleton className="h-16 max-w-sm" />
      )}
      <Tabs
        label={fm(tm.tabs)}
        value={tab}
        onValueChange={setTab}
        items={[
          {
            value: "details",
            label: fm(tm.details),
            content:
              tab === "details" ? (
                <div className="flex flex-col gap-8">
                  <ContactForm org={org} id={id} onContact={setContact} />
                  <div className="max-w-3xl">
                    <AttachmentsPanel org={org} recordType="contacts.Contact" recordId={id} />
                  </div>
                </div>
              ) : null,
          },
          {
            value: "activity",
            label: fm(tm.activity),
            content: tab === "activity" ? <ActivityTab org={org} id={id} /> : null,
          },
          {
            value: "statements",
            label: fm(tm.statements),
            content: tab === "statements" ? <StatementsTab org={org} id={id} /> : null,
          },
          {
            value: "reconciliation",
            label: fm(tm.reconciliation),
            content: tab === "reconciliation" ? <ReconciliationTab org={org} id={id} /> : null,
          },
        ]}
      />
    </div>
  );
}
