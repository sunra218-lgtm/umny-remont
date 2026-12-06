#!/bin/sh
# Ночная копия базы: сжатый дамп в томе backups, старше 14 дней удаляются.
# Если в .env заданы BACKUP_S3_* — копия ещё и уходит в хранилище вне сервера (Selectel S3).
# В конце отметка в базе (site_settings.backup_last): админка → «Пилот» видит, свежая ли копия.
set -eu
umask 077
name="/backups/umny-$(date +%Y-%m-%d-%H%M).sql.gz"
pg_dump -h db -U umny -d umny --no-owner | gzip > "$name.tmp"
mv "$name.tmp" "$name"
find /backups -name 'umny-*.sql.gz' -mtime +14 -delete
echo "Копия базы: $name"

offsite=false
if [ -n "${BACKUP_S3_BUCKET:-}" ] && [ -n "${BACKUP_S3_ACCESS_KEY:-}" ] && [ -n "${BACKUP_S3_SECRET_KEY:-}" ]; then
  command -v curl >/dev/null 2>&1 || apk add --no-cache -q curl >/dev/null
  endpoint="${BACKUP_S3_ENDPOINT:-https://s3.ru-1.storage.selcloud.ru}"
  region="${BACKUP_S3_REGION:-ru-1}"
  url="${endpoint%/}/${BACKUP_S3_BUCKET}/db/$(basename "$name")"
  if curl -fsS --retry 3 --aws-sigv4 "aws:amz:${region}:s3" \
      --user "${BACKUP_S3_ACCESS_KEY}:${BACKUP_S3_SECRET_KEY}" \
      -H "x-amz-content-sha256: UNSIGNED-PAYLOAD" \
      -T "$name" "$url"; then
    offsite=true
    echo "Копия отправлена в хранилище: ${BACKUP_S3_BUCKET}/db/$(basename "$name")"
  else
    echo "ВНИМАНИЕ: копию не удалось отправить в хранилище" >&2
  fi
fi

psql -h db -U umny -d umny -q -c "INSERT INTO site_settings (key, value, updated_at)
  VALUES ('backup_last', jsonb_build_object('at', now(), 'offsite', ${offsite}, 'file', '$(basename "$name")'), now())
  ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()" \
  || echo "Отметку о копии записать не удалось" >&2
