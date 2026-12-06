#!/usr/bin/env bash
# Перевод стенда moonra.pro из тестового режима в боевой. Запуск на сервере от root:
#   bash /opt/umny-remont/deploy/go-live.sh
# Что делает: проверяет deploy/.env, включает SMS.ru, хранилище S3 и (если есть ключ) Т-Банк,
# переносит фото с диска в хранилище, снимает общий пароль с кабинетов и убирает показ кода
# входа на экране, переключает update.sh на боевую сборку. Старый update.sh — update.sh.test:
#   cp /opt/umny-remont/update.sh.test /opt/umny-remont/update.sh && /opt/umny-remont/update.sh
set -euo pipefail
cd /opt/umny-remont
ENVF=deploy/.env
get() { sed -n "s/^$1=//p" "$ENVF" | tail -1; }
put() { if grep -q "^$1=" "$ENVF"; then sed -i "s#^$1=.*#$1=$2#" "$ENVF"; else echo "$1=$2" >> "$ENVF"; fi; }

missing=()
for k in SMSRU_API_ID S3_BUCKET S3_ACCESS_KEY S3_SECRET_KEY BOOTSTRAP_ADMIN_PHONES ACME_EMAIL JWT_SECRET BANK_WEBHOOK_SECRET POSTGRES_PASSWORD; do
  [ -n "$(get $k)" ] || missing+=("$k")
done
if [ "${#missing[@]}" -gt 0 ]; then
  echo "Не заполнено в $ENVF: ${missing[*]}"
  echo "Заполните (nano /opt/umny-remont/deploy/.env) и запустите снова. Ничего не изменено."
  exit 1
fi
if [ -n "$(get TBANK_CHARGE_TERMINAL_KEY)$(get TBANK_TERMINAL_KEY)" ]; then
  put BANK_BACKEND tbank
  bank="Т-Банк"
else
  put BANK_BACKEND fake
  bank="ИМИТАЦИЯ (ключа Т-Банка нет — оплата за сервис не списывается)"
fi
put SMS_PROVIDER smsru
put STORAGE_BACKEND s3
[ -n "$(get S3_ENDPOINT)" ] && [ "$(get S3_ENDPOINT)" != "https://storage.yandexcloud.net" ] || put S3_ENDPOINT https://s3.ru-1.storage.selcloud.ru
[ -n "$(get S3_REGION)" ] || put S3_REGION ru-1
[ -n "$(get DOMAIN)" ] || put DOMAIN moonra.pro

extra=""; [ -f deploy/local-fix.yml ] && extra="-f deploy/local-fix.yml"
C="docker compose -f deploy/docker-compose.prod.yml $extra --env-file $ENVF"

echo "1/4 Сборка боевой версии"
$C build backend web

echo "2/4 Перенос фото с диска в хранилище"
$C run --rm --no-deps backend python -m app.media_to_s3

echo "3/4 Запуск"
[ -f update.sh.test ] || cp update.sh update.sh.test
cat > update.sh <<'UPD'
#!/usr/bin/env bash
# Обновить платформу до свежего main (боевой режим, см. deploy/go-live.sh)
set -e
cd /opt/umny-remont && git pull -q
extra=""; [ -f deploy/local-fix.yml ] && extra="-f deploy/local-fix.yml"
docker compose -f deploy/docker-compose.prod.yml $extra --env-file deploy/.env up -d --build --remove-orphans
docker compose -f deploy/docker-compose.prod.yml $extra --env-file deploy/.env restart caddy
UPD
chmod +x update.sh
$C up -d --remove-orphans --force-recreate
$C restart caddy

echo "4/4 Проверка"
api=000
for i in $(seq 1 60); do
  api=$(curl -s -o /dev/null -w '%{http_code}' --resolve "$(get DOMAIN):443:127.0.0.1" "https://$(get DOMAIN)/api/v1/health" || true)
  [ "$api" = "200" ] && break
  sleep 5
done
echo "API: $api (нужно 200). Оплата: $bank. СМС: SMS.ru. Фото: хранилище $(get S3_BUCKET)."
echo "Админка → «Пилот» → «Готовность к работе» показывает, что ещё не подключено."
