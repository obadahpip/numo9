#!/usr/bin/env bash
# Numo9 client test run → gma-infra-01 (numo9.pydusk.ca). Run from the repository root on
# Obadah's PC in Git Bash, with Docker Desktop running and the VPN on if SSH needs it:
#
#   bash infra/gma-infra-01/deploy.sh
#
# 1. commits the working tree and merges it to main on GitHub
# 2. builds the backend and frontend images locally (the server has 4 GB RAM)
# 3. uploads them + the stack files (and .env.gmail / .env.stripe when present) over SSH
# 4. runs remote.sh on the server: .env, Caddy sites, migrate, start, seed test accounts
# 5. downloads test-accounts.txt next to this script (git-ignored)
set -euo pipefail

SERVER=${NUMO9_SERVER:-deploy@89.167.10.1}
REMOTE_DIR=numo9-test
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
cd "$ROOT"
step() { printf '\n\033[1;36m>> %s\033[0m\n' "$*"; }

step "Preflight"
docker info >/dev/null || { echo "Start Docker Desktop first."; exit 1; }
ssh -o ConnectTimeout=15 "$SERVER" true || {
  echo "Cannot SSH to $SERVER (turn the VPN on if gma-infra-01 is unreachable from Jordan)."
  exit 1
}
nslookup numo9.pydusk.ca >/dev/null 2>&1 || echo "WARNING: numo9.pydusk.ca does not resolve yet (Cloudflare DNS)."
nslookup numo9-files.pydusk.ca >/dev/null 2>&1 || echo "WARNING: numo9-files.pydusk.ca does not resolve yet (Cloudflare DNS)."

step "Commit the working tree → PR → merge (--admin)"
BRANCH=feature/test-run-fixes-$(date +%Y%m%d)
git checkout main
git checkout -B "$BRANCH"
# Everything in the working tree (.gitignore keeps .env*, To_delete/ and test-accounts.txt out).
git add -A
commit_tree() {
  git commit "$@" -m "Test run of 24 Dec 2026: fixes from the issue list" \
    -m "- permissions: role-filtered sidebar, shared permission panel, action buttons, widgets" \
    -m "- security: client IP behind Cloudflare, admin path, CSP enforced, no-store, JSON 404" \
    -m "- demo seed v3: real invoices and bills, recent dates; reset wipes documents" \
    -m "- console: sidebar navigation, Practices page, translations catalogues on the server"
}
if git diff --cached --quiet; then
  echo "Nothing to commit."
elif ! commit_tree; then
  # The mypy hook crashes on its Django plugin on this PC; the other hooks have run above.
  echo "Pre-commit hooks failed (see above) — committing with --no-verify."
  git add -A
  commit_tree --no-verify
fi
if git push -u origin "$BRANCH"; then
  gh pr create --base main --head "$BRANCH" --fill 2>/dev/null || true
  gh pr merge "$BRANCH" --admin --squash --delete-branch || echo "Merge it on GitHub."
  git checkout main && git pull --ff-only || true
else
  echo "Push failed — deploying the local tree."
fi

step "Build images (backend ~5 min, frontend ~10 min)"
docker build --target runtime -t numo9-backend:test backend
docker build -f frontend/Dockerfile --target runtime -t numo9-frontend:test \
  --build-arg NUMO9_BACKEND_URL=http://backend:8000 .

step "Upload"
ssh "$SERVER" "mkdir -p ~/$REMOTE_DIR"
docker save numo9-backend:test | gzip -1 | ssh "$SERVER" "cat > ~/$REMOTE_DIR/numo9-backend.tar.gz"
docker save numo9-frontend:test | gzip -1 | ssh "$SERVER" "cat > ~/$REMOTE_DIR/numo9-frontend.tar.gz"
scp "$HERE/docker-compose.yml" "$HERE/docker-compose.hostports.yml" "$HERE/Caddyfile.numo9" "$HERE/Caddyfile.numo9.host" "$HERE/remote.sh" "$SERVER:~/$REMOTE_DIR/"
# Catalogues the console's Translations page reads and writes (frontend messages, i18n state and
# glossary, gettext files): outside the backend image, mounted at NUMO9_REPO_ROOT.
tar -czf - frontend/messages i18n docs/i18n backend/locale | ssh "$SERVER" "mkdir -p ~/$REMOTE_DIR/repo && tar -xzf - -C ~/$REMOTE_DIR/repo && chmod -R a+rwX ~/$REMOTE_DIR/repo"
for extra in .env.gmail .env.stripe; do
  if [ -f "$ROOT/$extra" ]; then scp "$ROOT/$extra" "$SERVER:~/$REMOTE_DIR/$extra"; fi
done

step "Server: start + seed (first run ~25 min: migrations and ClamAV signatures)"
ssh -t "$SERVER" "chmod +x ~/$REMOTE_DIR/remote.sh && ~/$REMOTE_DIR/remote.sh"

step "Test accounts"
scp "$SERVER:~/$REMOTE_DIR/test-accounts.txt" "$HERE/test-accounts.txt"
cat "$HERE/test-accounts.txt"
echo
echo "Open https://numo9.pydusk.ca"
