import { defineMessages } from "@/i18n";

/** The two ways in of the hero (Q-01-T09, Z-03): the texts that go to the browser with the button. */
export const startMessages = defineMessages({
  startTrial: {
    id: "web.home.startTrial",
    defaultMessage: "Start free trial",
    description: "Primary call to action",
  },
  tryDemo: {
    id: "web.home.tryDemo",
    defaultMessage: "Try the demo",
    description: "Secondary call to action: instant demo",
  },
  workEmail: {
    id: "web.home.workEmail",
    defaultMessage: "Work email",
    description: "Field the trial button of the hero grows into",
  },
  trialGo: {
    id: "web.home.trialGo",
    defaultMessage: "Continue",
    description: "Button that leaves the hero's email field for the sign-up",
  },
});
