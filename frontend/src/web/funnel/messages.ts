import { defineMessages } from "@/i18n";

/** Sign-up funnel copy (Q-01-T15/T16) — original wording, for client review. */
export const funnelMessages = defineMessages({
  stepOf: {
    id: "web.funnel.stepOf",
    defaultMessage: "Step {step} of {total}",
    description: "Funnel progress text",
  },
  progress: {
    id: "web.funnel.progress",
    defaultMessage: "Sign-up steps",
    description: "Accessible name of the step list",
  },
  stepDone: {
    id: "web.funnel.stepDone",
    defaultMessage: "{label} (done)",
    description: "Screen-reader text of a finished step",
  },
  stepCurrent: {
    id: "web.funnel.stepCurrent",
    defaultMessage: "{label} (current step)",
    description: "Screen-reader text of the current step",
  },
  optional: { id: "web.funnel.optional", defaultMessage: "(optional)", description: "Field tag" },
  continue: { id: "web.funnel.continue", defaultMessage: "Continue", description: "Next step" },
  back: { id: "web.funnel.back", defaultMessage: "Back", description: "Previous step" },
  working: {
    id: "web.funnel.working",
    defaultMessage: "Creating your account…",
    description: "Submit button while the request runs",
  },
  stepAccount: {
    id: "web.funnel.stepAccount",
    defaultMessage: "Account",
    description: "Step label",
  },
  stepPractice: {
    id: "web.funnel.stepPractice",
    defaultMessage: "Practice",
    description: "Step label",
  },
  stepVerify: { id: "web.funnel.stepVerify", defaultMessage: "Verify", description: "Step label" },
  stepBusiness: {
    id: "web.funnel.stepBusiness",
    defaultMessage: "Business",
    description: "Step label",
  },
  stepPackage: {
    id: "web.funnel.stepPackage",
    defaultMessage: "Package",
    description: "Step label",
  },
  accountTitleAccountant: {
    id: "web.funnel.accountTitleAccountant",
    defaultMessage: "Create your free account",
    description: "Accountant funnel step 1 heading",
  },
  accountTitleTrial: {
    id: "web.funnel.accountTitleTrial",
    defaultMessage: "Start your free trial",
    description: "Trial funnel step 1 heading",
  },
  name: { id: "web.funnel.name", defaultMessage: "Your name", description: "Field label" },
  email: { id: "web.funnel.email", defaultMessage: "Email", description: "Field label" },
  password: { id: "web.funnel.password", defaultMessage: "Password", description: "Field label" },
  showPassword: {
    id: "web.funnel.showPassword",
    defaultMessage: "Show",
    description: "Show the password",
  },
  hidePassword: {
    id: "web.funnel.hidePassword",
    defaultMessage: "Hide",
    description: "Hide the password",
  },
  strengthEmpty: {
    id: "web.funnel.strengthEmpty",
    defaultMessage: "At least 12 characters. A short sentence works well.",
    description: "Password hint before typing",
  },
  strengthTooShort: {
    id: "web.funnel.strengthTooShort",
    defaultMessage: "Too short: use at least 12 characters.",
    description: "Password strength",
  },
  strengthFair: {
    id: "web.funnel.strengthFair",
    defaultMessage: "Strength: fair — a few more words make it stronger.",
    description: "Password strength",
  },
  strengthGood: {
    id: "web.funnel.strengthGood",
    defaultMessage: "Strength: good",
    description: "Password strength",
  },
  strengthStrong: {
    id: "web.funnel.strengthStrong",
    defaultMessage: "Strength: strong",
    description: "Password strength",
  },
  haveAccount: {
    id: "web.funnel.haveAccount",
    defaultMessage: "Already have an account?",
    description: "Lead-in to the sign-in link",
  },
  signIn: { id: "web.funnel.signIn", defaultMessage: "Sign in", description: "Link" },
  practiceTitle: {
    id: "web.funnel.practiceTitle",
    defaultMessage: "About your practice",
    description: "Accountant funnel step 2 heading",
  },
  practiceName: {
    id: "web.funnel.practiceName",
    defaultMessage: "Practice name",
    description: "Field label",
  },
  practiceHint: {
    id: "web.funnel.practiceHint",
    defaultMessage: "As your clients know it, e.g. 'Maple Leaf CPA'.",
    description: "Hint under the practice name",
  },
  province: {
    id: "web.funnel.province",
    defaultMessage: "Province or territory",
    description: "Field label",
  },
  provincePlaceholder: {
    id: "web.funnel.provincePlaceholder",
    defaultMessage: "Choose…",
    description: "Empty option of the province list",
  },
  freeForever: {
    id: "web.funnel.freeForever",
    defaultMessage: "Free for accountants, always. No card, no trial.",
    description: "Accountant funnel reassurance",
  },
  createPractice: {
    id: "web.funnel.createPractice",
    defaultMessage: "Create my practice",
    description: "Accountant funnel submit button",
  },
  sentTitle: {
    id: "web.funnel.sentTitle",
    defaultMessage: "Open the link we emailed you",
    description: "Heading after sign-up: verification email sent",
  },
  sentBody: {
    id: "web.funnel.sentBody",
    defaultMessage:
      "We sent a link to {email}. Open it within 3 days to verify your address — then you can sign in.",
    description: "After sign-up; {email} is the address entered",
  },
  sentNextAccountant: {
    id: "web.funnel.sentNextAccountant",
    defaultMessage: "After you sign in, your practice home opens. It's free — no card needed.",
    description: "What happens after verification (accountant)",
  },
  sentNextTrial: {
    id: "web.funnel.sentNextTrial",
    defaultMessage: "After you sign in, your organisation opens with 30 days of every product.",
    description: "What happens after verification (trial)",
  },
  sentSpam: {
    id: "web.funnel.sentSpam",
    defaultMessage: "Nothing after a few minutes? Look in your spam or junk folder.",
    description: "After sign-up: what to do if the email doesn't arrive",
  },
  sentRetry: {
    id: "web.funnel.sentRetry",
    defaultMessage: "Use a different email address",
    description: "Back to step 1 to fix the email",
  },
  nameRequired: {
    id: "web.funnel.nameRequired",
    defaultMessage: "Enter your full name, e.g. 'Dana Lee'.",
    description: "Validation",
  },
  emailInvalid: {
    id: "web.funnel.emailInvalid",
    defaultMessage: "Enter an email address like name@example.ca.",
    description: "Validation",
  },
  passwordTooShort: {
    id: "web.funnel.passwordTooShort",
    defaultMessage: "Use at least 12 characters.",
    description: "Validation",
  },
  practiceRequired: {
    id: "web.funnel.practiceRequired",
    defaultMessage: "Enter your practice's name, e.g. 'Maple Leaf CPA'.",
    description: "Validation",
  },
  provinceRequired: {
    id: "web.funnel.provinceRequired",
    defaultMessage: "Choose your province or territory.",
    description: "Validation",
  },
  errorSummary: {
    id: "web.funnel.errorSummary",
    defaultMessage:
      "{count, plural, one {Fix # thing to continue:} other {Fix # things to continue:}}",
    description: "Error summary heading",
  },
  errorLink: {
    id: "web.funnel.errorLink",
    defaultMessage: "{field}: {message}",
    description: "One line of the error summary",
  },
  alreadySignedIn: {
    id: "web.funnel.alreadySignedIn",
    defaultMessage: "You're already signed in. Sign out first to create another account.",
    description: "Sign-up refused because a session exists",
  },
});
