#!/usr/bin/env bash
# Runs ON gma-infra-01 (called by deploy.sh over SSH, from ~/numo9-test).
# Loads the images, writes .env once, joins the existing Caddy to numo9-edge, adds the
# numo9 sites to its Caddyfile, starts the stack, migrates and seeds the test run.
set -euo pipefail
cd "$(dirname "$0")"

HOST=numo9.pydusk.ca
FILES_HOST=numo9-files.pydusk.ca
log() { printf '\n\033[1;33m== %s\033[0m\n' "$*"; }
rand() { head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "${1:-40}"; }

log "1/9 Load images"
for image in numo9-backend.tar.gz numo9-frontend.tar.gz; do
  if [ -f "$image" ]; then gunzip -c "$image" | docker load && rm -f "$image"; fi
done

log "2/9 .env"
if [ ! -f .env ]; then
  key=$(head -c 32 /dev/urandom | base64 | tr -d '\n')
  mailpit_pw=$(rand 16)
  cat > .env <<EOF
NUMO9_HOST=$HOST
NUMO9_FILES_HOST=$FILES_HOST
NUMO9_RELEASE=test-run-$(date +%Y%m%d)
POSTGRES_PASSWORD=$(rand 32)
DJANGO_SECRET_KEY=$(rand 60)
NUMO9_FIELD_ENCRYPTION_KEYS='{"k1":"$key"}'
NUMO9_FIELD_ENCRYPTION_ACTIVE_KEY=k1
MINIO_ROOT_PASSWORD=$(rand 32)
PROVIDER_STUB_TOKEN=$(rand 32)
MAILPIT_UI_AUTH=numo9:$mailpit_pw
EOF
  chmod 600 .env
fi
# Django admin on a non-guessable path (added once to an existing .env too).
grep -q '^NUMO9_ADMIN_PATH=' .env || echo "NUMO9_ADMIN_PATH=manage-$(rand 12 | tr 'A-Z' 'a-z')" >> .env
# Optional files copied by deploy.sh: Gmail SMTP and Stripe test-mode keys.
sed -i '/^DJANGO_EMAIL_/d;/^STRIPE_/d' .env
if [ -f .env.gmail ]; then
  user=$(grep -E '^EMAIL_HOST_USER=' .env.gmail | cut -d= -f2- | tr -d '\r')
  pass=$(grep -E '^EMAIL_HOST_PASSWORD=' .env.gmail | cut -d= -f2- | tr -d '\r' | tr -d ' ')
  if [ -n "$user" ] && [ -n "$pass" ]; then
    {
      echo "DJANGO_EMAIL_HOST=smtp.gmail.com"
      echo "DJANGO_EMAIL_PORT=587"
      echo "DJANGO_EMAIL_USE_TLS=true"
      echo "DJANGO_EMAIL_HOST_USER=$user"
      echo "DJANGO_EMAIL_HOST_PASSWORD=$pass"
      echo "DJANGO_DEFAULT_FROM_EMAIL=Numo9 <$user>"
    } >> .env
    echo "Email: Gmail SMTP ($user)"
  fi
else
  echo "Email: Mailpit (https://$HOST/mailpit/)"
fi
if [ -f .env.stripe ]; then
  if grep -qE '^STRIPE_SECRET_KEY=sk_live' .env.stripe; then
    echo "Refusing live Stripe keys on the test run." >&2
  else
    grep -E '^STRIPE_(SECRET_KEY|PUBLISHABLE_KEY|WEBHOOK_SECRET|CONNECT_WEBHOOK_SECRET)=' .env.stripe | tr -d '\r' >> .env || true
    echo "Payments: Stripe test mode"
  fi
else
  echo "Payments: off (no .env.stripe)"
fi
# shellcheck disable=SC1091
set -a; . ./.env; set +a

log "3/9 Memory (swap for builds / ClamAV)"
if [ "$(swapon --show --noheadings | wc -l)" = "0" ]; then
  if sudo -n true 2>/dev/null; then
    sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile \
      && sudo swapon /swapfile && echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
  else
    echo "No swap and no passwordless sudo: continuing without swap."
  fi
fi
free -m

log "4/9 Docker network numo9-edge + existing Caddy"
docker network inspect numo9-edge >/dev/null 2>&1 || docker network create numo9-edge
CADDY=$(docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /caddy/ && $1 != "numo9-static" {print $1; exit}')
if [ -n "$CADDY" ]; then
  echo "Caddy container: $CADDY"
  docker network connect numo9-edge "$CADDY" 2>/dev/null || true
elif systemctl is-active --quiet caddy 2>/dev/null; then
  echo "Caddy runs on the host (systemd): Numo9 on 127.0.0.1 ports."
  export COMPOSE_FILE=docker-compose.yml:docker-compose.hostports.yml
else
  echo "No Caddy found (container or systemd) on this host." >&2
  exit 1
fi

log "5/9 Start data services"
docker compose up -d postgres redis minio mailpit clamav provider-stub

log "6/9 Migrate (first run ~15 min)"
# Migrations run inside the running backend container (a one-off `compose run` container could
# not resolve `postgres` on this host).
docker compose up -d --no-deps backend
for _ in $(seq 1 30); do
  [ "$(docker inspect -f '{{.State.Running}}' numo9-backend 2>/dev/null)" = "true" ] && break
  sleep 2
done
docker compose exec -T backend getent hosts postgres || {
  echo "backend cannot resolve postgres — networks:" >&2
  docker inspect -f '{{json .NetworkSettings.Networks}}' numo9-backend >&2
  exit 1
}
docker compose exec -T backend python manage.py migrate --noinput
docker compose exec -T --user root backend python manage.py collectstatic --noinput -v 0
docker compose restart backend

log "7/9 Start app"
docker compose up -d backend worker beat frontend static

log "8/9 Caddy sites"
if [ -n "$CADDY" ]; then
  CADDYFILE=$(docker inspect "$CADDY" --format '{{range .Mounts}}{{if eq .Destination "/etc/caddy/Caddyfile"}}{{.Source}}{{end}}{{end}}')
  if [ -z "$CADDYFILE" ]; then
    dir=$(docker inspect "$CADDY" --format '{{range .Mounts}}{{if eq .Destination "/etc/caddy"}}{{.Source}}{{end}}{{end}}')
    [ -n "$dir" ] && CADDYFILE="$dir/Caddyfile"
  fi
  SNIPPET=Caddyfile.numo9
else
  CADDYFILE=/etc/caddy/Caddyfile
  SNIPPET=Caddyfile.numo9.host
fi
if [ -z "$CADDYFILE" ] || [ ! -f "$CADDYFILE" ]; then
  echo "Caddyfile not found — add $SNIPPET to the Caddy config by hand, then reload." >&2
else
  echo "Caddyfile: $CADDYFILE"
  # The numo9 block is rewritten on every run (so a changed snippet reaches the server): the
  # other sites' config is kept, the old block between the markers is dropped, the new one added.
  sed "s#__NUMO9_ADMIN_PATH__#${NUMO9_ADMIN_PATH%/}#g" "$SNIPPET" > .caddy-numo9.rendered
  sed '/numo9 test run (begin)/,/numo9 test run (end)/d' "$CADDYFILE" > .caddy-merged
  cat .caddy-numo9.rendered >> .caddy-merged
  if [ -w "$CADDYFILE" ]; then
    cp "$CADDYFILE" "$CADDYFILE.bak-$(date +%Y%m%d%H%M)"
    cat .caddy-merged > "$CADDYFILE"
  else
    sudo -n cp "$CADDYFILE" "$CADDYFILE.bak-$(date +%Y%m%d%H%M)"
    sudo -n tee "$CADDYFILE" < .caddy-merged >/dev/null
  fi
  rm -f .caddy-merged .caddy-numo9.rendered
  if [ -n "$CADDY" ]; then
    docker exec "$CADDY" caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
    docker exec "$CADDY" caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
  else
    caddy validate --config "$CADDYFILE" --adapter caddyfile && sudo -n systemctl reload caddy
  fi
fi

log "9/9 Seed the test run"
docker compose exec -T backend python manage.py files_buckets || echo "files_buckets failed (check https://$FILES_HOST DNS)"
echo "Waiting for ClamAV signatures (first start downloads them, up to ~15 min)…"
for _ in $(seq 1 90); do
  docker compose exec -T clamav clamdcheck.sh >/dev/null 2>&1 && { echo "ClamAV ready"; break; }
  sleep 10
done
for _ in $(seq 1 60); do
  docker compose exec -T backend python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status==200 else 1)" 2>/dev/null && break
  sleep 5
done
docker compose exec -T backend python manage.py seed_test_run --domain "$HOST" --out /tmp/test-accounts.txt --reset-passwords
docker compose exec -T backend python manage.py seed_cutover_checklist || echo "seed_cutover_checklist failed (console › Cut-over stays empty)"
docker compose cp backend:/tmp/test-accounts.txt ./test-accounts.txt
chmod 600 ./test-accounts.txt
echo
echo "Django admin (website CMS): https://$HOST/$(grep '^NUMO9_ADMIN_PATH=' .env | cut -d= -f2-)/"
echo "Mailpit login (when Gmail is not used): $(grep MAILPIT_UI_AUTH .env | cut -d= -f2-)"
docker compose ps
curl -fsS -o /dev/null -w "https://$HOST/healthz → %{http_code}\n" "https://$HOST/healthz" || true
