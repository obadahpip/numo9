// Y-01-T03: lint-staged for mobile/, run by the pre-commit framework (.pre-commit-config.yaml,
// hook `mobile-lint-staged`) — not by Husky. pre-commit already stashes unstaged changes, so
// the hook runs `lint-staged --no-stash`. Prettier is the repository-wide `prettier` hook.
// Only staged files under mobile/ are matched (this config's directory).
module.exports = {
  "*.{ts,tsx,js,mjs,cjs}": "eslint --max-warnings=0 --no-warn-ignored",
  // Types are checked for the whole project (a change can break another file): no file list.
  "*.{ts,tsx}": () => "tsc --noEmit",
};
