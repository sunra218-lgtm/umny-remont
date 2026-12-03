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
  ('moonra_brand', 'moonra (moonra.pro, «Умный ремонт») — платформа ремонта квартир и домов под ключ: от идеи до реализации в одном месте, с прозрачной ценой.
Заказчикам: дизайн-проект со сметой по плану БТИ и картинки будущих комнат (виртуальный дизайнер Мира); проверенные бригады предлагают свою цену на смету, заказчик выбирает сам; деньги этапа резервируются в банке и переходят подрядчику только после приёмки и подписи акта кодом из СМС; эксперт делает замер, экспертизу и приёмку этапов; работа по техкартам с допусками и ежедневный фотоотчёт; онлайн-камеры на объекте; личный куратор; смета не растёт без подписи заказчика; плохого подрядчика можно заменить, деньги за непринятую работу остаются у заказчика. Модель «Надзор»: своя бригада заказчика плюс наш эксперт и CRM. Услуги «Ремонт с душой» (живой дизайнер ведёт интерьер) и «Люкс» (VIP-мастера и дизайнерская мебель).
Бригадам и мастерам: заказы без поиска и рекламы, деньги этапа в резерве до начала работ, выплата после подписи акта, понятная приёмка по техкарте и чек-листу, договор с подписью обеих сторон, приложение без установки (ссылка в СМС), рейтинг и портфолио.
Партнёрам (дизайнеры, эксперты, магазины): проекты доходят до стройки, заказы на замеры и приёмку, продажи материалов по смете.', 'Описание moonra для сценариста. Править можно в NocoDB')
ON CONFLICT (key) DO NOTHING;
