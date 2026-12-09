"use client";

import { useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "../components";
import type { MoveinInfo } from "../movein";

type Config = {
  enabled: boolean;
  offer_after_acceptance: boolean;
  sms_after_acceptance: boolean;
  offer_in_design: boolean;
  manager_order: boolean;
  renders_per_object: number;
  tier_factors: Record<string, number>;
};

type Partner = {
  id: string;
  name: string;
  categories: string[];
  site_url: string | null;
  link_template: string;
  ad_label: string | null;
  perk: string | null;
  note: string | null;
  sort: number;
  is_active: boolean;
  clicks: number;
  items: number;
  example_link: string;
};

type Draft = Omit<Partner, "id" | "clicks" | "items" | "example_link">;

const EMPTY: Draft = {
  name: "",
  categories: [],
  site_url: null,
  link_template: "",
  ad_label: null,
  perk: null,
  note: null,
  sort: 100,
  is_active: true,
};

const SWITCHES: { key: keyof Config; title: string; on: string; off: string }[] = [
  {
    key: "enabled",
    title: "«Заезжай и живи» целиком",
    on: "Заказчики собирают комплект квартиры: мебель, кухня, техника, текстиль и декор по комнатам. На каждом объекте модуль ещё можно выключить в блоке «Что делает сервис».",
    off: "Раздела нет ни у кого. Собранные комплекты сохранятся и вернутся при включении.",
  },
  {
    key: "offer_after_acceptance",
    title: "Предложение после приёмки ремонта",
    on: "Когда заказчик принял последний этап, на странице объекта появляется «Ремонт принят. Заезжайте и живите» с готовым комплектом.",
    off: "После приёмки ничего не предлагаем — заказчик откроет раздел сам.",
  },
  {
    key: "sms_after_acceptance",
    title: "СМС с предложением",
    on: "Вместе с предложением уходит СМС — только тем, кто дал согласие на рекламные сообщения.",
    off: "Без СМС, только блок на сайте.",
  },
  {
    key: "offer_in_design",
    title: "Шаг в дизайн-проекте",
    on: "В конце дизайн-проекта есть шаг «Заезжай и живи»: можно обставить квартиру ещё до ремонта.",
    off: "Шага в дизайн-проекте нет.",
  },
  {
    key: "manager_order",
    title: "Кнопка «Передать менеджеру»",
    on: "Заказчик отдаёт весь комплект менеджеру: появляется заказ мебели в очереди «Люкс», менеджер готовит предложение.",
    off: "Только покупка у партнёров по ссылкам.",
  },
];

/** Админка: выключатели «Заезжай и живи» и партнёры по категориям. */
export function MoveinTab() {
  const [cfg, setCfg] = useState<Config | null>(null);
  const [info, setInfo] = useState<MoveinInfo | null>(null);
  const [partners, setPartners] = useState<Partner[] | null>(null);
  const [edit, setEdit] = useState<{ id: string | null; draft: Draft } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    Promise.all([api<Config>("/admin/movein/config"), api<MoveinInfo>("/movein/info"), api<Partner[]>("/admin/movein/partners")]).then(
      ([c, i, p]) => {
        setCfg(c);
        setInfo(i);
        setPartners(p);
      },
      (err) => setError(errorText(err)),
    );
  }, []);

  async function saveCfg(next: Config) {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      setCfg(await api<Config>("/admin/movein/config", { method: "PUT", body: next }));
      setSaved(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function savePartner(e: FormEvent) {
    e.preventDefault();
    if (!edit) return;
    setBusy(true);
    setError(null);
    try {
      const body = { ...edit.draft, site_url: edit.draft.site_url || null };
      setPartners(
        await api<Partner[]>(edit.id ? `/admin/movein/partners/${edit.id}` : "/admin/movein/partners", {
          method: edit.id ? "PUT" : "POST",
          body,
        }),
      );
      setEdit(null);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (!cfg || !info || !partners) return <div className="card">{error ? <ErrorNote text={error} /> : "Загрузка…"}</div>;
  const d = edit?.draft;
  const setD = (patch: Partial<Draft>) => setEdit((x) => (x ? { ...x, draft: { ...x.draft, ...patch } } : x));

  return (
    <>
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Заезжай и живи</h2>
        <p className="muted">
          Готовая к жизни квартира после ремонта: мебель, кухня, техника, свет, текстиль (постельное бельё, полотенца, шторы), посуда и
          декор. Наш доход — комиссия партнёров по ссылкам; деньги за мебель платформа не держит. Заказ через менеджера идёт по пути
          «Люкс».
        </p>
        {SWITCHES.map((s) => (
          <div key={s.key} className="boxed" style={{ marginBottom: 12 }}>
            <div className="row between">
              <b>
                {s.title}: {cfg[s.key] ? "включено" : "выключено"}
              </b>
              <button type="button" className="secondary small" disabled={busy} onClick={() => void saveCfg({ ...cfg, [s.key]: !cfg[s.key] })}>
                {cfg[s.key] ? "Выключить" : "Включить"}
              </button>
            </div>
            <p className="muted small" style={{ margin: "6px 0 0" }}>
              {cfg[s.key] ? s.on : s.off}
            </p>
          </div>
        ))}
        <div className="grid2">
          <div>
            <label htmlFor="mv-renders">Картинок с мебелью на объект</label>
            <input
              id="mv-renders"
              type="number"
              min={0}
              max={50}
              value={cfg.renders_per_object}
              onChange={(e) => setCfg({ ...cfg, renders_per_object: Number(e.target.value) })}
            />
          </div>
          {Object.entries(info.tiers).map(([k, title]) => (
            <div key={k}>
              <label htmlFor={`mv-tier-${k}`}>Цены уровня «{title}» к «Базовому», ×</label>
              <input
                id={`mv-tier-${k}`}
                type="number"
                step="0.1"
                min={0.2}
                max={20}
                value={cfg.tier_factors[k] ?? 1}
                onChange={(e) => setCfg({ ...cfg, tier_factors: { ...cfg.tier_factors, [k]: Number(e.target.value) } })}
              />
            </div>
          ))}
          <div className="row" style={{ gridColumn: "1 / -1" }}>
            <button className="primary small" disabled={busy} onClick={() => void saveCfg(cfg)}>
              Сохранить
            </button>
            {saved && <span className="ok">Сохранено</span>}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="row between">
          <h2 style={{ margin: 0 }}>Партнёры по категориям</h2>
          <button className="secondary small" onClick={() => setEdit({ id: null, draft: { ...EMPTY } })}>
            Добавить партнёра
          </button>
        </div>
        <p className="muted small">
          Партнёр с меньшим «порядком» предлагается в комплекте первым; заказчик может выбрать другого магазина той же категории.
          Партнёрские ссылки — реклама: укажите маркировку (ООО, ИНН, erid), она видна рядом со ссылкой.
        </p>
        {Object.entries(info.categories).map(([cat, title]) => {
          const list = partners.filter((p) => p.categories.includes(cat));
          return (
            <div key={cat} style={{ marginBottom: 12 }}>
              <b>{title}</b>
              {list.length ? (
                <ul className="small" style={{ margin: "4px 0 0" }}>
                  {list.map((p) => (
                    <li key={p.id}>
                      <button className="link" onClick={() => setEdit({ id: p.id, draft: { ...p } })}>
                        {p.name}
                      </button>
                      {!p.is_active && <span className="badge warn">выключен</span>}
                      <span className="muted">
                        {" "}
                        · переходов {p.clicks}, позиций в комплектах {p.items}
                        {p.perk ? ` · ${p.perk}` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted small" style={{ margin: "4px 0 0" }}>
                  Партнёра нет — позиции этой категории показываются без ссылки.
                </p>
              )}
            </div>
          );
        })}
        {d && (
          <form className="grid2 boxed" onSubmit={savePartner}>
            <div>
              <label htmlFor="hp-name">Название</label>
              <input id="hp-name" value={d.name} onChange={(e) => setD({ name: e.target.value })} required minLength={2} maxLength={100} />
            </div>
            <div>
              <label htmlFor="hp-site">Сайт</label>
              <input id="hp-site" type="url" value={d.site_url ?? ""} onChange={(e) => setD({ site_url: e.target.value })} placeholder="https://" />
            </div>
            <fieldset style={{ gridColumn: "1 / -1" }}>
              <legend>Категории</legend>
              {Object.entries(info.categories).map(([cat, title]) => (
                <label key={cat} className="check" style={{ marginRight: 12 }}>
                  <input
                    type="checkbox"
                    checked={d.categories.includes(cat)}
                    onChange={(e) =>
                      setD({ categories: e.target.checked ? [...d.categories, cat] : d.categories.filter((c) => c !== cat) })
                    }
                  />
                  <span>{title}</span>
                </label>
              ))}
            </fieldset>
            <div style={{ gridColumn: "1 / -1" }}>
              <label htmlFor="hp-link">Партнёрская ссылка</label>
              <input
                id="hp-link"
                value={d.link_template}
                onChange={(e) => setD({ link_template: e.target.value })}
                required
                placeholder="https://shop.ru/search?q={q}&utm_source=moonra"
              />
              <p className="muted small">{"{q}"} заменяется названием позиции — получится поиск на сайте партнёра. Без {"{q}"} ссылка ведёт на одну страницу.</p>
            </div>
            <div style={{ gridColumn: "1 / -1" }}>
              <label htmlFor="hp-ad">Маркировка рекламы</label>
              <input
                id="hp-ad"
                value={d.ad_label ?? ""}
                onChange={(e) => setD({ ad_label: e.target.value })}
                maxLength={300}
                placeholder="Реклама. ООО «Магазин», ИНН 0000000000, erid: …"
              />
            </div>
            <div>
              <label htmlFor="hp-perk">Что получает клиент</label>
              <input id="hp-perk" value={d.perk ?? ""} onChange={(e) => setD({ perk: e.target.value })} maxLength={200} placeholder="Скидка 10 %" />
            </div>
            <div>
              <label htmlFor="hp-sort">Порядок</label>
              <input id="hp-sort" type="number" min={0} max={10000} value={d.sort} onChange={(e) => setD({ sort: Number(e.target.value) })} />
            </div>
            <div style={{ gridColumn: "1 / -1" }}>
              <label htmlFor="hp-note">Заметка для себя (комиссия, контакты, условия)</label>
              <textarea id="hp-note" value={d.note ?? ""} onChange={(e) => setD({ note: e.target.value })} rows={2} maxLength={4000} />
            </div>
            <label className="check" style={{ gridColumn: "1 / -1" }}>
              <input type="checkbox" checked={d.is_active} onChange={(e) => setD({ is_active: e.target.checked })} />
              <span>Работает: предлагать заказчикам</span>
            </label>
            <div className="row" style={{ gridColumn: "1 / -1" }}>
              <button type="submit" className="primary small" disabled={busy || !d.categories.length}>
                Сохранить партнёра
              </button>
              <button type="button" className="link small" onClick={() => setEdit(null)}>
                Отмена
              </button>
            </div>
          </form>
        )}
        <ErrorNote text={error} />
      </div>
    </>
  );
}
