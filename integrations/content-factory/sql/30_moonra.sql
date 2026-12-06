-- Пакет moonra для контент-завода (AI Video Studio): заказы от платформы moonra.pro
-- и контент-план рекламы. Можно запускать повторно: ничего не ломает и не стирает.

-- Откуда проект: studio — завод придумал сам, platform — заказ платформы moonra.pro.
ALTER TABLE projects ADD COLUMN IF NOT EXISTS source  VARCHAR(20) NOT NULL DEFAULT 'studio';
-- Бриф заказа (обезличенный): для design — стиль, комнаты, картинки; для ad — аудитория и идея.
-- Для роликов из плана — строка плана, призыв и ссылка.
ALTER TABLE projects ADD COLUMN IF NOT EXISTS brief   JSONB;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS lang    VARCHAR(5) NOT NULL DEFAULT 'ru';
ALTER TABLE projects ADD COLUMN IF NOT EXISTS plan_id INTEGER;
CREATE INDEX IF NOT EXISTS idx_projects_source ON projects (source, status);

-- Контент-план: каждое утро P1 берёт строки на сегодня вместо свободных тем.
CREATE TABLE IF NOT EXISTS moonra_plan (
    id          SERIAL PRIMARY KEY,
    plan_date   DATE NOT NULL,
    slot        VARCHAR(5) NOT NULL,              -- время публикации, МСК
    rubric      VARCHAR(80) NOT NULL,
    goal        VARCHAR(40) NOT NULL,             -- Клиенты | Партнёры
    title       VARCHAR(250) NOT NULL,
    hook        TEXT NOT NULL,                    -- первая фраза ролика
    cta         TEXT NOT NULL,                    -- последняя фраза и первая строка подписи
    cta_code    VARCHAR(10),
    channels    TEXT,
    language    VARCHAR(5) NOT NULL DEFAULT 'ru',
    project_id  UUID REFERENCES projects(id) ON DELETE SET NULL,  -- какой ролик снят по строке
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (plan_date, slot)
);

INSERT INTO settings (key, value, note) VALUES
  ('platform_key_sha256', '', 'Отпечаток ключа платформы moonra.pro (sha256). Вносит install.sh, сам ключ хранится только на платформе'),
  ('platform_design_auto_approve', '1', '1 = ролик по дизайн-проекту заказчика уходит на сайт сразу, без кнопки «Принять»; 0 = только после «Принять»'),
  ('moonra_utm_campaign', 'dec26', 'utm_campaign в ссылках роликов из контент-плана'),
  ('moonra_brand_assets', '{"logo":"https://moonra.pro/brand/faza/video-logo.png","end_v":"https://moonra.pro/brand/faza/video-end-v.png","end_h":"https://moonra.pro/brand/faza/video-end-h.png"}', 'Логотип в углу и финальная заставка для ежедневных роликов (P1). Заказы с платформы приносят логотип текущего стиля сами'),
  ('moonra_brand', 'moonra (moonra.pro, «Умный ремонт») — сервис для ремонта квартир и домов: от идеи до реализации в одном месте. Мы не строительная компания и не посредник в деньгах: договор и все платежи за ремонт — напрямую между заказчиком и строителем, комиссия с ремонта 0. Заказчик платит нам только за сервис.
Заказчикам: бесплатный старт (калькулятор, одна визуализация, черновая смета); ИИ-дизайн-проект — виртуальный дизайнер Мира рисует каждую комнату, дизайнер проверяет, сразу ведомость материалов с артикулами магазинов; смета по расценкам выбранной заказчиком бригады или фирмы; материалы списком по этапам; строитель присылает отчёт по каждому этапу по чек-листу, Мира проверяет фото; акты этапов подписывают обе стороны, заказчик платит строителю после акта; допработы только через допсоглашение с подписью заказчика; шаблон договора; по желанию — независимый приёмщик moonra на скрытые работы и финальную приёмку со списком недочётов. Свою бригаду можно подключить, для неё это бесплатно.
Строителям: на объектах заказчика всё бесплатно — смета по своим расценкам, отчёты за пару минут, акты, допсоглашения, портфолио из принятых актов; приложение без установки; для своих клиентов — пакет «Свой объект», для бригад — CRM.
Риэлторам: визуализации квартир «после ремонта» для показов и объявлений (с подписью «визуализация»), черновая смета для покупателя, партнёрское вознаграждение за приведённых клиентов.
Приёмщикам: выезды на приёмку рядом с домом, оплата за каждый выезд, чек-лист в телефоне, акт собирает Мира.
Не обещать заказы бригадам, резерв денег в банке, камеры, куратора — этого в сервисе нет.', 'Описание moonra для сценариста. Править можно в NocoDB')
ON CONFLICT (key) DO NOTHING;

-- ТЗ ролика из плана: аудитория, сюжет по кадрам и текст за кадром (основа для сценариста P1).
ALTER TABLE moonra_plan ADD COLUMN IF NOT EXISTS audience  VARCHAR(20);
ALTER TABLE moonra_plan ADD COLUMN IF NOT EXISTS plot      TEXT;
ALTER TABLE moonra_plan ADD COLUMN IF NOT EXISTS voiceover TEXT;

-- Автопубликация в соцсети (P6): одна строка — один ролик в одной соцсети.
CREATE TABLE IF NOT EXISTS moonra_publications (
    id          SERIAL PRIMARY KEY,
    project_id  UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    channel     VARCHAR(20) NOT NULL,                 -- telegram | vk | youtube | instagram
    status      VARCHAR(20) NOT NULL DEFAULT 'pending', -- pending | processing | done | failed
    external_id TEXT,                                 -- id поста/видео в соцсети (у Instagram сначала id контейнера)
    url         TEXT,
    attempts    INTEGER NOT NULL DEFAULT 0,
    error       TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    updated_at  TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (project_id, channel)
);
CREATE INDEX IF NOT EXISTS idx_moonra_pub_status ON moonra_publications (status, updated_at);

-- Настройки автопубликации. Ключи соцсетей вносит владелец в NocoDB (таблица settings), в репозитории их нет.
INSERT INTO settings (key, value, note) VALUES
  ('publish_enabled', '0', '1 = P6 публикует принятые ролики контент-плана в соцсети в их время (09:00, 19:00 МСК); 0 = выключено'),
  ('publish_channels', 'telegram,vk,youtube', 'Куда публиковать, через запятую: telegram, vk, youtube, instagram. Дзен забирает посты из Telegram-канала сам (бот @zen_sync_bot)'),
  ('publish_auto_approve', '0', '1 = ролик плана публикуется в своё время, даже если не нажали «Принять»; 0 = только принятые'),
  ('tg_channel_id', '', 'Telegram-канал для публикации: @имя_канала. Бот завода должен быть в нём администратором'),
  ('vk_group_id', '', 'ID сообщества VK (число без минуса)'),
  ('vk_token', '', 'Ключ доступа пользователя VK с правами video, wall, groups, offline (администратор сообщества)'),
  ('yt_client_id', '', 'YouTube: OAuth Client ID (Google Cloud, YouTube Data API v3)'),
  ('yt_client_secret', '', 'YouTube: OAuth Client secret'),
  ('yt_refresh_token', '', 'YouTube: refresh token владельца канала (scope youtube.upload)'),
  ('yt_privacy', 'public', 'YouTube: public | unlisted | private. Пока проект Google не прошёл проверку, YouTube делает загрузки приватными'),
  ('ig_user_id', '', 'Instagram: ID профессионального аккаунта (Graph API)'),
  ('ig_token', '', 'Instagram: долгий ключ доступа с правом instagram_content_publish')
ON CONFLICT (key) DO NOTHING;
