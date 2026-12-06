# Запуск на сервере пилота

Всё работает на одном сервере в российском облаке (152-ФЗ: персональные данные хранятся в РФ).
Наружу открыты только порты 80 и 443. HTTPS-сертификат Caddy получает и продлевает сам.

## Что нужно заранее

| Что | Где взять |
|---|---|
| Виртуальная машина: 4 vCPU, 8 ГБ памяти, 80 ГБ SSD, Ubuntu 24.04 | Яндекс Облако (ru-central1) или Selectel (Москва) |
| Домен, A-запись на IP сервера | регистратор домена |
| Бакет для фото (приватный) и статический ключ доступа | Yandex Object Storage или S3 Selectel |
| Договор с SMS-шлюзом | SMS.ru или МТС Exolve. До подключения коды входа видны только в журнале сервера |

## Первый запуск

```bash
# на сервере
curl -fsSL https://get.docker.com | sh
git clone https://github.com/sunra218-lgtm/umny-remont.git && cd umny-remont
cp deploy/.env.example deploy/.env
nano deploy/.env          # заполнить; пароли и ключи: openssl rand -hex 32
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env up -d --build
```

Через 2–3 минуты сайт открывается по `https://ДОМЕН`. Первый вход с телефона из `BOOTSTRAP_ADMIN_PHONES`
даёт права администратора платформы.

Сервер сам откажется запускаться, если забыты обязательные настройки: свой `JWT_SECRET`, свой
`BANK_WEBHOOK_SECRET`, адрес с `https://`, выключенный показ кода на экране.

## Обновление

```bash
cd umny-remont && git pull
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env up -d --build
```

Миграции базы применяются сами при старте backend.

## Резервные копии

Контейнер `backup` каждую ночь в 03:00 МСК делает сжатую копию базы в том `backups` и хранит 14 дней.
Фото лежат в Object Storage, у бакета включите версионирование.

Сделать копию сейчас и скопировать её с сервера:

```bash
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env exec backup sh /backup.sh
docker cp umny-backup-1:/backups ./backups
```

Восстановить в пустую базу (проверено на копии):

```bash
C="docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env"
$C stop backend worker
$C exec db psql -U umny -d postgres -c "DROP DATABASE umny" -c "CREATE DATABASE umny"
$C exec backup sh -c 'gunzip -c /backups/umny-ГГГГ-ММ-ДД-ЧЧММ.sql.gz | psql -h db -U umny -d umny'
$C start backend worker
```

Раз в месяц восстанавливайте копию в отдельную базу и проверяйте, что она читается.

## Журналы и проверка

```bash
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env ps
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env logs -f backend worker
curl https://ДОМЕН/api/v1/health      # {"status":"ok"}
```

## Защита

- Заголовки безопасности (CSP, HSTS, запрет встраивания) ставят сайт, API и Caddy.
- Не больше 300 запросов в минуту и 60 изменяющих с одного IP (`RATE_LIMIT_PER_MINUTE`,
  `RATE_LIMIT_WRITES_PER_MINUTE`). IP берётся из заголовка, который ставит Caddy; подделать его снаружи нельзя.
- Описание API (`/api/docs`) на сервере выключено.
- Банк на пилоте — имитация, пока нет тестового доступа Т-Банка. Боевые платежи — спринт 8.

## Перевод стенда в боевой режим

Стенд moonra.pro работает в тестовом режиме: код входа на экране, кабинеты под общим паролем,
СМС и оплата — имитация, фото на диске сервера. Перевод в боевой — одной командой на сервере,
после того как в `/opt/umny-remont/deploy/.env` вписаны ключи (образец — `deploy/.env.example`):

| Что | Строки в .env |
|---|---|
| SMS.ru | `SMSRU_API_ID`, `SMS_SENDER` (имя отправителя после одобрения) |
| Хранилище фото Selectel S3 | `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` (адрес и регион ru-1 по умолчанию) |
| Копия базы вне сервера | `BACKUP_S3_BUCKET`, `BACKUP_S3_ACCESS_KEY`, `BACKUP_S3_SECRET_KEY` |
| Т-Банк (оплата сервиса) | `TBANK_CHARGE_TERMINAL_KEY`, `TBANK_CHARGE_PASSWORD`, `TBANK_RECEIPT_TAXATION` |
| Администраторы, почта для сертификата | `BOOTSTRAP_ADMIN_PHONES`, `ACME_EMAIL` |

```bash
bash /opt/umny-remont/deploy/go-live.sh
```

Скрипт проверит, что всё заполнено (если нет — ничего не меняет), перенесёт фото в хранилище,
снимет общий пароль, включит SMS.ru и Т-Банк (без ключа банка оплата останется имитацией)
и переключит `update.sh` на боевую сборку. Вернуть тестовый режим:
`cp /opt/umny-remont/update.sh.test /opt/umny-remont/update.sh && /opt/umny-remont/update.sh`.

Что подключено, а что ещё нет, видно в админке → «Пилот» → «Готовность к работе». Там же —
свежая ли ночная копия базы и ушла ли она за пределы сервера. Если служба копий перезапускалась
ночью, при старте она сама делает пропущенную копию.

Потолок расхода на нейросети (картинки на объект и на платформу за 30 дней, вопросы Мире в сутки)
задаётся в админке → «Нейросети» → «Потолок расхода», там же выключатель.

## Тестовый стенд одной командой

Для показов и тестов, пока нет СМС-шлюза и договора с банком. На чистом сервере Ubuntu 24.04 от root:

```bash
curl -fsSL https://raw.githubusercontent.com/sunra218-lgtm/umny-remont/main/deploy/test-stand.sh | bash
```

Скрипт обновляет систему, включает файрвол и fail2ban, ставит Docker, забирает код в `/opt/umny-remont`
и запускает платформу (`deploy/test-stand.yml` поверх боевой сборки): код входа виден на экране, банк и СМС
на имитации, фото на диске сервера. Публичные страницы сайта (`/`, `/builders`, `/partners`, `/investors`,
`/legal/…`) и заявка с них открыты всем. Кабинеты, вход, админка и остальной API закрыты общим логином `test`
и паролем из `/root/umny-test-access.txt`.
Домен по умолчанию `moonra.pro` (другой: `DOMAIN=… bash`). Сайт открывается и по http, и по https, когда
Caddy получит сертификат. Обновить стенд: `/opt/umny-remont/update.sh`.
