import { defineMessages } from "@/i18n";

export const m = defineMessages({
  crumb: { id: "training.crumb", defaultMessage: "Help · Training", description: "Breadcrumb" },
  title: { id: "training.title", defaultMessage: "Training", description: "Page heading" },
  sessionName: {
    id: "training.sessionName",
    defaultMessage: "{id} — {title}",
    description: "A session's id and title, e.g. S04 — Core books",
  },
  intro: {
    id: "training.intro",
    defaultMessage:
      "Short recorded sessions for each role, with chapters and a transcript. Tick a session when you've watched it.",
    description: "Text under the Training heading",
  },
  search: {
    id: "training.search",
    defaultMessage: "Search sessions and chapters",
    description: "Label of the training search box",
  },
  role: { id: "training.role", defaultMessage: "For", description: "Label of the role filter" },
  allRoles: { id: "training.allRoles", defaultMessage: "Everyone", description: "Role filter" },
  roleName: {
    id: "training.roleName",
    defaultMessage:
      "{role, select, platform_owner {Platform owner} practice_admin {Practice admin} accountant {Accountant} payroll_specialist {Payroll specialist} org_owner {Organisation owner} org_user {Organisation user} employee {Employee} other {{role}}}",
    description: "A role of the training plan",
  },
  core: {
    id: "training.core",
    defaultMessage: "Core for {roles}",
    description: "Roles a session is a must-watch for",
  },
  meta: {
    id: "training.meta",
    defaultMessage: "{minutes} min · {chapters, plural, one {# chapter} other {# chapters}}",
    description: "Length and chapters of a session",
  },
  watched: { id: "training.watched", defaultMessage: "Watched", description: "Watched badge" },
  notPublished: {
    id: "training.notPublished",
    defaultMessage: "Recording coming",
    description: "Badge: the session's recording isn't published yet",
  },
  count: {
    id: "training.count",
    defaultMessage: "{count, plural, =0 {No session matches} one {# session} other {# sessions}}",
    description: "Live count of the library list",
  },
  loading: { id: "training.loading", defaultMessage: "Loading…", description: "Loading" },
  error: {
    id: "training.error",
    defaultMessage: "The training library didn't load. Try again.",
    description: "Error",
  },
  retry: { id: "training.retry", defaultMessage: "Try again", description: "Button" },
  notFound: {
    id: "training.notFound",
    defaultMessage: "There's no training session with this name.",
    description: "Unknown session",
  },
  back: { id: "training.back", defaultMessage: "All training sessions", description: "Link" },
  chapters: { id: "training.chapters", defaultMessage: "Chapters", description: "Heading" },
  playFrom: {
    id: "training.playFrom",
    defaultMessage: "Play from {time}: {title}",
    description: "Accessible name of a chapter button",
  },
  transcript: { id: "training.transcript", defaultMessage: "Transcript", description: "Heading" },
  transcriptMissing: {
    id: "training.transcriptMissing",
    defaultMessage: "The transcript is published with the recording.",
    description: "No transcript yet",
  },
  transcriptError: {
    id: "training.transcriptError",
    defaultMessage: "The transcript didn't load.",
    description: "Transcript fetch failed",
  },
  emptyTitle: {
    id: "training.emptyTitle",
    defaultMessage: "The recording isn't published yet",
    description: "Player empty state title",
  },
  emptyBody: {
    id: "training.emptyBody",
    defaultMessage:
      "The chapters below show what the session covers. Until the recording is ready, read the session's script or the guides.",
    description: "Player empty state text",
  },
  script: { id: "training.script", defaultMessage: "Read the script", description: "Link" },
  markWatched: {
    id: "training.markWatched",
    defaultMessage: "I've watched this session",
    description: "Watched checkbox",
  },
  savedWatched: {
    id: "training.savedWatched",
    defaultMessage: "{watched, select, true {Marked as watched.} other {Watched tick removed.}}",
    description: "Announcement after the tick changes",
  },
  saveError: {
    id: "training.saveError",
    defaultMessage: "The tick wasn't saved. Try again.",
    description: "Watched toggle failed",
  },
  videoLabel: {
    id: "training.videoLabel",
    defaultMessage: "Recording: {title}",
    description: "Accessible name of the video player",
  },
  captions: { id: "training.captions", defaultMessage: "English captions", description: "Track" },
  watchHow: {
    id: "training.watchHow",
    defaultMessage: "Watch how",
    description: "Contextual link from a screen to its training chapter",
  },
  watchHowLabel: {
    id: "training.watchHowLabel",
    defaultMessage: "Watch how: {chapter}",
    description: "Accessible name of a Watch how link",
  },
});
