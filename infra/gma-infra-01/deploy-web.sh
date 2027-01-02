#!/usr/bin/env bash
# Web-only deploy → gma-infra-01 (numo9.pydusk.ca). Run from the repository root on Obadah's PC, in
# Git Bash or Command Prompt, with Docker Desktop running:
#
#   bash infra/gma-infra-01/deploy-web.sh
#
# For a change that only touches the frontend. It builds the frontend image from this checkout,
# uploads it and restarts the frontend container. Nothing is committed, migrated or seeded: the
# database, the test accounts and the other containers stay as they are (deploy.sh does all of it).
#
# The image in use before stays on the server as numo9-frontend:previous. To go back:
#
#   bash infra/gma-infra-01/deploy-web.sh --back
set -euo pipefail

SERVER=${NUMO9_SERVER:-deploy@89.167.10.1}
REMOTE_DIR=numo9-test
SITE=https://numo9.pydusk.ca
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE/../.."
step() { printf '\n\033[1;36m>> %s\033[0m\n' "$*"; }

# In Command Prompt `bash` starts WSL, whose home has no SSH key for the server ("Permission denied
# (publickey)"): go on in Git Bash, which uses the key in C:\Users\<name>\.ssh.
case "$(uname -sr)" in
  Linux*[Mm]icrosoft*)
    git_bash="/mnt/c/Program Files/Git/bin/bash.exe"
    [ -f "$git_bash" ] || { echo "This is WSL, without the SSH key. Run it in Git Bash."; exit 1; }
    exec "$git_bash" infra/gma-infra-01/deploy-web.sh "$@"
    ;;
esac

# Runs on the server: $1 is "load" (the uploaded image) or "back" (the one before it).
remote() {
  ssh "$SERVER" "bash -s -- $1 $REMOTE_DIR" <<'REMOTE'
set -euo pipefail
cd ~/"$2"
if [ "$1" = load ]; then
  # Run twice with the same image, it must not become its own "image before".
  image_id() { docker image inspect -f '{{.Id}}' numo9-frontend:test 2>/dev/null || true; }
  before=$(image_id)
  [ -z "$before" ] || docker tag numo9-frontend:test numo9-frontend:replaced
  gunzip -c numo9-frontend.tar.gz | docker load
  rm -f numo9-frontend.tar.gz
  if [ -n "$before" ]; then
    [ "$before" = "$(image_id)" ] || docker tag numo9-frontend:replaced numo9-frontend:previous
    docker rmi numo9-frontend:replaced >/dev/null
  fi
else
  docker tag numo9-frontend:previous numo9-frontend:test
fi
# As remote.sh: with Caddy on the host itself, the stack publishes its ports on 127.0.0.1.
if ! docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /caddy/ && $1 != "numo9-static"' | grep -q . \
  && systemctl is-active --quiet caddy 2>/dev/null; then
  export COMPOSE_FILE=docker-compose.yml:docker-compose.hostports.yml
fi
docker compose up -d --no-deps frontend </dev/null
for _ in $(seq 1 40); do
  state=$(docker inspect -f '{{.State.Health.Status}}' numo9-frontend)
  [ "$state" = healthy ] && { echo "frontend: healthy"; exit 0; }
  sleep 3
done
echo "frontend: $state after 2 minutes" >&2
docker logs --tail 40 numo9-frontend >&2
exit 1
REMOTE
}

step "Preflight"
free_mb=$(ssh -o ConnectTimeout=15 "$SERVER" "df -Pm / | awk 'NR == 2 { print \$4 }'") \
  || { echo "Cannot SSH to $SERVER."; exit 1; }
if [ "${1:-}" = --back ]; then
  step "Server: the image before"
  remote back
  exit 0
fi
# The image takes about 0.5 GB there. A full disk would stop the databases of every site on it.
if [ "$free_mb" -lt 1500 ]; then
  echo "Only $free_mb MB free on the server. Remove its old untagged images, then run this again:"
  echo "  ssh $SERVER docker image prune -f"
  exit 1
fi
docker info >/dev/null || { echo "Start Docker Desktop first."; exit 1; }
echo "$(git rev-parse --abbrev-ref HEAD) $(git log -1 --format='%h %s')"

step "Build the frontend image (~10 min)"
docker build -f frontend/Dockerfile --target runtime -t numo9-frontend:test \
  --build-arg NUMO9_BACKEND_URL=http://backend:8000 .

step "Upload"
docker save numo9-frontend:test | gzip -1 | ssh "$SERVER" "cat > ~/$REMOTE_DIR/numo9-frontend.tar.gz"
# The texts the console's Translations page shows; the copy there before is kept beside it.
tar -czf - frontend/messages i18n | ssh "$SERVER" "cd ~/$REMOTE_DIR/repo &&
  tar -czf ../catalogues-before.tar.gz frontend/messages i18n && tar -xzf - &&
  { chmod -R a+rwX frontend/messages i18n 2>/dev/null || true; }"

step "Server: restart the frontend"
remote load

step "Check"
for path in /en /fr /login; do
  printf '%s%s → ' "$SITE" "$path"
  curl -s -o /dev/null -w '%{http_code}\n' "$SITE$path"
done
