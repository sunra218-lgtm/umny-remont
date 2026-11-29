#!/usr/bin/env bash
# Установка тестового стенда на чистый сервер Ubuntu 24.04 одной командой (от root):
#   curl -fsSL https://raw.githubusercontent.com/sunra218-lgtm/umny-remont/main/deploy/test-stand.sh | bash
# Повторный запуск безопасен: обновляет код и пересобирает, пароли не меняет.
set -euo pipefail

# Всё внутри main: при запуске через "curl | bash" скрипт читается целиком до начала работы.
main() {

DOMAIN="${DOMAIN:-moonra.pro}"
BRANCH="${BRANCH:-main}"
DIR=/opt/umny-remont
LOG=/root/umny-setup.log
exec > >(tee -a "$LOG") 2>&1
export DEBIAN_FRONTEND=noninteractive

step() { echo; echo "=== $* ==="; }

step "1/7 Обновление системы"
apt-get update -q
apt-get -yq -o Dpkg::Options::=--force-confold full-upgrade
apt-get install -yq git curl ufw fail2ban unattended-upgrades openssl ca-certificates
systemctl enable --now unattended-upgrades fail2ban >/dev/null 2>&1 || true
timedatectl set-timezone Europe/Moscow || true
rm -f /root/head

step "2/7 Файл подкачки и файрвол"
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw allow 22/tcp >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable

step "3/7 Docker"
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh || apt-get install -yq docker.io docker-compose-v2
fi
systemctl enable --now docker
if ! docker pull -q postgres:16-alpine >/dev/null 2>&1; then
  echo "Docker Hub недоступен напрямую, включаю зеркала"
  mkdir -p /etc/docker
  echo '{"registry-mirrors":["https://mirror.gcr.io","https://dockerhub.timeweb.cloud"]}' > /etc/docker/daemon.json
  systemctl restart docker
  docker pull -q postgres:16-alpine
fi
docker compose version

step "4/7 Код платформы"
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" fetch -q origin "$BRANCH" && git -C "$DIR" checkout -q "$BRANCH" && git -C "$DIR" reset -q --hard "origin/$BRANCH"
else
  git clone -q -b "$BRANCH" https://github.com/sunra218-lgtm/umny-remont.git "$DIR"
fi
cd "$DIR"

step "5/7 Настройки"
ENVF=deploy/.env
if [ ! -f "$ENVF" ]; then
  PASS=$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 12)
  HASH=$(docker run --rm caddy:2-alpine caddy hash-password --plaintext "$PASS" | tr -d "\r\n" | base64 -w0)
  umask 077
  cat > "$ENVF" <<ENV
DOMAIN=$DOMAIN
ACME_EMAIL=admin@$DOMAIN
PUBLIC_BASE_URL=http://$DOMAIN
POSTGRES_PASSWORD=$(openssl rand -hex 32)
JWT_SECRET=$(openssl rand -hex 32)
BANK_WEBHOOK_SECRET=$(openssl rand -hex 32)
BANK_BACKEND=fake
BOOTSTRAP_ADMIN_PHONES=+79990000001
PLATFORM_INN=0000000000
PLATFORM_LEGAL_NAME=ООО «Умный ремонт»
STORAGE_BACKEND=local
ASSISTANT_BACKEND=search
DESIGN_PLAN_READER=manual
DESIGN_RENDERER=preview
WEB_CONCURRENCY=2
BASIC_AUTH_USER=test
BASIC_AUTH_HASH=$HASH
ENV
  printf 'Сайт: https://%s (или http://%s)\nЛогин: test\nПароль: %s\nАдмин: +79990000001, код входа виден на экране\n' \
    "$DOMAIN" "$DOMAIN" "$PASS" > /root/umny-test-access.txt
  chmod 600 /root/umny-test-access.txt
fi
# Метка «пароль уже введён» для замка сайта (добавляется и в старые установки).
grep -q '^STAND_GATE_TOKEN=' "$ENVF" || echo "STAND_GATE_TOKEN=$(openssl rand -hex 24)" >> "$ENVF"
cat > /opt/umny-remont/update.sh <<'UPD'
#!/usr/bin/env bash
# Обновить стенд до свежего main
set -e
cd /opt/umny-remont && git pull -q
# deploy/local-fix.yml — необязательные правки только для этого сервера (не в git).
extra=""; [ -f deploy/local-fix.yml ] && extra="-f deploy/local-fix.yml"
docker compose -f deploy/docker-compose.prod.yml -f deploy/test-stand.yml $extra --env-file deploy/.env up -d --build
# Caddy перечитывает свои правила (замок, адреса) только при перезапуске.
docker compose -f deploy/docker-compose.prod.yml -f deploy/test-stand.yml $extra --env-file deploy/.env restart caddy
UPD
chmod +x /opt/umny-remont/update.sh

EXTRA=""; [ -f deploy/local-fix.yml ] && EXTRA="-f deploy/local-fix.yml"
C="docker compose -f deploy/docker-compose.prod.yml -f deploy/test-stand.yml $EXTRA --env-file deploy/.env"

step "6/7 Сборка и запуск (10–15 минут)"
$C up -d --build

step "7/7 Проверка"
PASS=$(sed -n 's/^Пароль: //p' /root/umny-test-access.txt)
site=000; api=000
for i in $(seq 1 90); do
  api=$(curl -s -o /dev/null -w '%{http_code}' -u "test:$PASS" -H "Host: $DOMAIN" http://127.0.0.1/api/v1/health || true)
  site=$(curl -s -o /dev/null -w '%{http_code}' -u "test:$PASS" -H "Host: $DOMAIN" http://127.0.0.1/ || true)
  [ "$api" = "200" ] && [ "$site" = "200" ] && break
  sleep 5
done
echo "Проверка: API $api, сайт $site (нужно 200 и 200)"
https_ok=no
for i in $(seq 1 36); do
  code=$(curl -s -o /dev/null -w '%{http_code}' --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/" || true)
  if [ "$code" = "401" ]; then https_ok=yes; break; fi
  sleep 5
done
if [ "$https_ok" = yes ]; then
  sed -i "s#^PUBLIC_BASE_URL=.*#PUBLIC_BASE_URL=https://$DOMAIN#" deploy/.env
  $C up -d backend worker
  echo "HTTPS-сертификат получен."
else
  echo "HTTPS-сертификат пока не выдан: сайт работает по http://$DOMAIN"
fi
$C ps

echo
echo "================ ГОТОВО ================"
cat /root/umny-test-access.txt
echo "HTTPS: $https_ok"
echo "Журнал установки: $LOG"
echo "========================================"
}

main "$@"
