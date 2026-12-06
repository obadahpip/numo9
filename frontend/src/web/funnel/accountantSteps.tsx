"use client";

import { useFormatMessage } from "@/i18n";

import { SelectInput, TextInput } from "./fields";
import { funnelMessages as m } from "./messages";
import { PROVINCES } from "./provinces";
import { accountStep, SignupFunnel, type FunnelConfig, type StepProps } from "./SignupFunnel";

function PracticeFields({ values, set, errors }: StepProps) {
  const fm = useFormatMessage();
  return (
    <>
      <TextInput
        id="practiceName"
        label={fm(m.practiceName)}
        hint={fm(m.practiceHint)}
        value={values.practiceName}
        onChange={(v) => set("practiceName", v)}
        error={errors.practiceName}
        autoComplete="organization"
      />
      <SelectInput
        id="province"
        label={fm(m.province)}
        placeholder={fm(m.provincePlaceholder)}
        value={values.province}
        onChange={(v) => set("province", v)}
        error={errors.province}
        options={PROVINCES.map((p) => ({ value: p.code, label: fm(p.name) }))}
      />
    </>
  );
}

/**
 * Accountant funnel (Q-01-T15): (1) your account → (2) your practice: name and province — sends
 * the sign-up (path "accountant": a free practice, A-02) → (3) verify your email.
 */
export const ACCOUNTANT_FUNNEL: FunnelConfig = {
  path: "accountant",
  steps: [
    accountStep(m.accountTitleAccountant),
    {
      id: "practice",
      label: m.stepPractice,
      title: m.practiceTitle,
      fields: ["practiceName", "province"],
      validate: (values, fm) => ({
        ...(values.practiceName.trim() ? {} : { practiceName: fm(m.practiceRequired) }),
        ...(values.province ? {} : { province: fm(m.provinceRequired) }),
      }),
      render: (props) => <PracticeFields {...props} />,
      submit: m.createPractice,
      note: m.freeForever,
    },
  ],
  verifyLabel: m.stepVerify,
  sentNext: m.sentNextAccountant,
  body: (values) => ({ practice_name: values.practiceName.trim(), province: values.province }),
  params: {
    name: "name",
    email: "email",
    password: "password",
    password1: "password",
    practice_name: "practiceName",
    province: "province",
  },
};

/** Client entry of the accountant funnel page (the config holds functions: client-side only). */
export function AccountantFunnel({ locale }: { locale: string }) {
  return <SignupFunnel config={ACCOUNTANT_FUNNEL} locale={locale} />;
}
