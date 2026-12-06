#!/usr/bin/env bash
# Установка пакета moonra на сервер контент-завода. Запускать от пользователя menuxa:
#   bash ~/ai-video-studio/moonra/install.sh <отпечаток ключа из админки moonra.pro>
#
# Что делает (только внутри ~/ai-video-studio и compose-проекта ai_video_studio):
#   1) бэкап баз завода и выгрузка текущих процессов n8n в ~/ai-video-studio/backups;
#   2) таблицы и настройки moonra (sql/30_moonra.sql), описание и контент-план (sql/31_*.sql … 39_*.sql);
#   3) отпечаток ключа платформы в settings.platform_key_sha256;
#   4) импорт процессов P2, P4, P5, P1, P6 и их публикация; перезапуск только контейнера n8n.
# Не трогает: /opt/menuxa, чужие контейнеры, nginx, systemd, cron, ufw. Без sudo и без prune.
set -euo pipefail

HASH="${1:-}"
STUDIO="$HOME/ai-video-studio"
PACK="$(cd "$(dirname "$0")" && pwd)"
cd "$STUDIO"
[ -f docker-compose.yml ] || { echo "Нет $STUDIO/docker-compose.yml"; exit 1; }
if [ -n "$HASH" ] && ! [[ "$HASH" =~ ^[0-9a-f]{64}$ ]]; then
  echo "Отпечаток должен быть из 64 символов 0-9a-f (скопируйте из админки → «Контент-завод»)"; exit 1
fi

dc() { docker compose -p ai_video_studio "$@"; }
psql_studio() { dc exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' ; }
n8n() { dc exec -T -e N8N_RUNNERS_BROKER_PORT=5690 n8n n8n "$@"; }

STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p backups && chmod 700 backups

echo "1/5 Бэкап"
if [ -x scripts/backup_db.sh ]; then scripts/backup_db.sh || echo "  бэкап баз не удался — продолжаю, процессы всё равно выгружу"; fi
n8n export:workflow --all --output=/tmp/wf-before-moonra.json >/dev/null
dc exec -T n8n cat /tmp/wf-before-moonra.json > "backups/workflows-before-moonra-$STAMP.json"
chmod 600 "backups/workflows-before-moonra-$STAMP.json"
echo "  процессы до установки: backups/workflows-before-moonra-$STAMP.json"

echo "2/5 Таблицы и контент-план"
psql_studio < "$PACK/sql/30_moonra.sql"
for f in "$PACK"/sql/3[1-9]_*.sql; do psql_studio < "$f"; done

if [ -n "$HASH" ]; then
  echo "3/5 Ключ платформы"
  printf "UPDATE settings SET value='%s', updated_at=NOW() WHERE key='platform_key_sha256';\n" "$HASH" | psql_studio
else
  echo "3/5 Ключ платформы: отпечаток не передан, оставляю как есть"
fi

echo "4/5 Процессы n8n"
dc exec -T n8n sh -c 'cat > /tmp/moonra_workflows.json' < "$PACK/n8n/moonra_workflows.json"
n8n import:workflow --input=/tmp/moonra_workflows.json
# Сначала вызываемые, потом вызывающие.
for id in p2studiovideo001 p4moonrascript01 p5moonraapi0001 p1studiodaily001 p6moonrapublish1; do
  n8n publish:workflow --id="$id"
done

echo "5/5 Перезапуск n8n"
dc --profile tunnel up -d --force-recreate n8n
for i in $(seq 1 30); do
  if curl -fsS -o /dev/null "http://127.0.0.1:${N8N_HOST_PORT:-15678}/healthz" 2>/dev/null; then break; fi
  sleep 2
done

# После старта n8n включает адреса процессов не сразу — ждём до двух минут.
CODE=000
for i in $(seq 1 24); do
  CODE="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${N8N_HOST_PORT:-15678}/webhook/moonra/jobs?id=ping" || true)"
  [ "$CODE" = "401" ] && break
  sleep 5
done
if [ "$CODE" = "401" ]; then
  echo "Готово. Адрес для платформы: https://n8n.$(grep -E '^DOMAIN=' .env | cut -d= -f2)/webhook/moonra"
  echo "Дальше: админка moonra.pro → «Контент-завод» → «Проверить связь»."
else
  echo "Внимание: проверка адреса /webhook/moonra/jobs ответила $CODE (ожидали 401 без ключа)."
  echo "Откат процессов: n8n import:workflow --input=<файл из backups> и publish:workflow."
  exit 2
fi
