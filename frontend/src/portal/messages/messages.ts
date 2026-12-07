import { defineMessages } from "@/i18n";

/** The client portal's messages with the accountant (O-05-T10). */
export const pc = defineMessages({
  title: {
    id: "portalChat.title",
    defaultMessage: "Messages",
    description: "Heading of the Messages section",
  },
  intro: {
    id: "portalChat.intro",
    defaultMessage:
      "Talk to your accountant here. Everyone in your organisation with the portal sees these conversations.",
    description: "Under the heading",
  },
  threads: {
    id: "portalChat.threads",
    defaultMessage: "Conversations",
    description: "Heading of the thread list",
  },
  unread: {
    id: "portalChat.unread",
    defaultMessage: "{count, plural, one {# unread} other {# unread}}",
    description: "Unread count of a thread",
  },
  noThreads: {
    id: "portalChat.noThreads",
    defaultMessage: "No conversations yet",
    description: "Empty list title",
  },
  noThreadsBody: {
    id: "portalChat.noThreadsBody",
    defaultMessage: "Start one to ask your accountant a question or send them a file.",
    description: "Empty list body",
  },
  newThread: {
    id: "portalChat.newThread",
    defaultMessage: "New conversation",
    description: "Button / heading: start a thread",
  },
  subject: {
    id: "portalChat.subject",
    defaultMessage: "Subject",
    description: "Field label",
  },
  body: {
    id: "portalChat.body",
    defaultMessage: "Message",
    description: "Field label",
  },
  attach: {
    id: "portalChat.attach",
    defaultMessage: "Attach a file",
    description: "File input label",
  },
  attached: {
    id: "portalChat.attached",
    defaultMessage: "Attached: {name}",
    description: "A file ready to send",
  },
  remove: {
    id: "portalChat.remove",
    defaultMessage: "Remove {name}",
    description: "Remove an attachment before sending",
  },
  uploading: {
    id: "portalChat.uploading",
    defaultMessage: "Uploading {name}… {percent} %",
    description: "Upload progress",
  },
  uploadFailed: {
    id: "portalChat.uploadFailed",
    defaultMessage: "{name} couldn't be uploaded.",
    description: "Upload error",
  },
  refusedType: {
    id: "portalChat.refusedType",
    defaultMessage: "{name}: this type of file can't be attached.",
    description: "Refused file type",
  },
  refusedSize: {
    id: "portalChat.refusedSize",
    defaultMessage: "{name}: files can be 25 MB at most.",
    description: "Refused file size",
  },
  send: {
    id: "portalChat.send",
    defaultMessage: "Send",
    description: "Send button",
  },
  start: {
    id: "portalChat.start",
    defaultMessage: "Start the conversation",
    description: "Submit a new thread",
  },
  cancel: {
    id: "portalChat.cancel",
    defaultMessage: "Cancel",
    description: "Cancel a new thread",
  },
  sent: {
    id: "portalChat.sent",
    defaultMessage: "Message sent.",
    description: "Status after sending",
  },
  sendFailed: {
    id: "portalChat.sendFailed",
    defaultMessage: "The message couldn't be sent.",
    description: "Error when sending failed",
  },
  withPractice: {
    id: "portalChat.withPractice",
    defaultMessage: "With {practice}",
    description: "Who the conversation is with",
  },
  ownNotes: {
    id: "portalChat.ownNotes",
    defaultMessage: "Your organisation only",
    description: "A thread without a practice",
  },
  from: {
    id: "portalChat.from",
    defaultMessage: "{name} · {when}",
    description: "Author and time of a message",
  },
  practiceSide: {
    id: "portalChat.practiceSide",
    defaultMessage: "{name} (your accountant)",
    description: "A message author from the practice",
  },
  download: {
    id: "portalChat.download",
    defaultMessage: "Download {name}",
    description: "Attachment download button",
  },
  back: {
    id: "portalChat.back",
    defaultMessage: "Back to conversations",
    description: "Link from a thread to the list",
  },
  loadFailed: {
    id: "portalChat.loadFailed",
    defaultMessage: "Your messages couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "portalChat.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  loading: {
    id: "portalChat.loading",
    defaultMessage: "Loading…",
    description: "Loading status",
  },
});
