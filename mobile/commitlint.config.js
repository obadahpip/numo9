// Y-01-T03: commitlint — conventional rules adapted to this repository's real commit style.
//
// Our subjects start with the task id(s), not a conventional type:
//   "Y-01-T03: tooling for mobile"            one atomic task (the brief's format)
//   "Y-01-T05, Y-01-T06: core components"     inseparable tasks
//   "X-03-T11…T12: portal in French"          a range;  "T-04 / T-03 / T-05: docs" a list
// Conventional headers ("feat(sales): …", "fix: …", "dev: …") stay valid too.
// The header is parsed as "<type>(<scope>)!: <subject>" and `numo9/type` accepts a task-id list
// or a conventional type. Run from the repository root by the pre-commit `commit-msg` hook.
const TASK_ID = String.raw`[A-Z]{1,3}-\d{2}[A-Z]?(?:-T\d{2}[a-z]?)?(?:(?:…|\.\.\.|-)T?\d{2}[a-z]?)?`;
const TASK_IDS = new RegExp(String.raw`^${TASK_ID}(?:\s*(?:,|/|\+|&)\s*${TASK_ID})*$`);
const TYPES = [
  "build",
  "chore",
  "ci",
  "dev",
  "docs",
  "feat",
  "fix",
  "perf",
  "refactor",
  "revert",
  "style",
  "test",
];

module.exports = {
  extends: ["@commitlint/config-conventional"],
  parserPreset: {
    parserOpts: {
      headerPattern: /^([^:()]+?)(?:\(([^)]*)\))?!?: (.+)$/,
      headerCorrespondence: ["type", "scope", "subject"],
    },
  },
  plugins: [
    {
      rules: {
        "numo9/type": (parsed) => {
          const type = parsed.type ?? "";
          const ok = TASK_IDS.test(type) || TYPES.includes(type);
          return [
            ok,
            `start the subject with the task id ("Y-01-T03: …", "Y-01-T05, Y-01-T06: …") ` +
              `or a conventional type (${TYPES.join(", ")})`,
          ];
        },
      },
    },
  ],
  rules: {
    "numo9/type": [2, "always"],
    // Replaced by numo9/type: task ids are upper case and not in the conventional list.
    "type-enum": [0],
    "type-case": [0],
    // Subjects are plain sentences ("Expo project in mobile/ …"), sometimes starting with a name.
    "subject-case": [0],
    "header-max-length": [2, "always", 100],
    // Bodies carry tables, URLs and test output; squash-merge bodies list every commit.
    "body-max-line-length": [0],
    "footer-max-line-length": [0],
  },
};
