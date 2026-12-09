"use client";

import { useCallback, useEffect, useState } from "react";

import { api, download, errorText } from "@/lib/api";

import { ErrorNote } from "../components";

type Row = { code: string; title: string; variants: number; images: number; videos: number; revisions: number };
type Pack = {
  key: string;
  title: string;
  about: string;
  price_rub: number;
  variants: number;
  images: number;
  revisions: number;
  videos: number;
  on: boolean;
};
type Purchase = { id: string; object_id: string; address: string; title: string; price_minor: number; status: string; created_at: string };
type PacksCfg = { packs_on: boolean; revisions_on: boolean; packs: Pack[]; purchases: Purchase[] };
type Cfg = { on: boolean; library_on: boolean; tariffs: Row[] };

type Item = {
  id: string;
  kind: "image" | "video";
  style: string | null;
  room_type: string | null;
  status: "new" | "ok" | "excluded" | "withdrawn" | "used";
  url: string | null;
  created_at: string;
  consent_version: string;
  consent_at: string;
  used_at: string | null;
  used_in: string | null;
};
type Library = { library_on: boolean; counts: Record<string, number>; items: Item[]; added: number };

const STATUS: Record<Item["status"], string> = {
  new: "Новые",
  ok: "Подходят",
  excluded: "Убраны",
  used: "Использованы",
  withdrawn: "Согласие отозвано",
};
const STYLE: Record<string, string> = {
  scandi: "Сканди",
  minimal: "Минимализм",
  loft: "Лофт",
  neoclassic: "Неоклассика",
  japandi: "Японди",
};
const ROOM: Record<string, string> = {
  living: "гостиная",
  bedroom: "спальня",
  kitchen: "кухня",
  bathroom: "санузел",
  hallway: "прихожая",
  kids: "детская",
  balcony: "балкон",
};

/** Админка → «Дизайн и контент»: лимиты дизайна по тарифам и библиотека непринятых вариантов. */
export function DesignContentTab() {
  return (
    <>
      <QuotaCard />
      <PacksCard />
      <LibraryCard />
    </>
  );
}

function QuotaCard() {
  const [cfg, setCfg] = useState<Cfg | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<Cfg>("/admin/design/quota")
      .then(setCfg)
      .catch((err) => setError(errorText(err)));
  }, []);

  async function save(next: Cfg) {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const tariffs = Object.fromEntries(
        next.tariffs.map((t) => [t.code, { variants: t.variants, images: t.images, videos: t.videos, revisions: t.revisions }]),
      );
      setCfg(await api<Cfg>("/admin/design/quota", { method: "PUT", body: { on: next.on, library_on: next.library_on, tariffs } }));
      setSaved(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  function set(code: string, key: "variants" | "images" | "videos" | "revisions", value: string) {
    if (!cfg) return;
    const n = Math.max(0, Math.floor(Number(value) || 0));
    setCfg({ ...cfg, tariffs: cfg.tariffs.map((t) => (t.code === code ? { ...t, [key]: n } : t)) });
    setSaved(false);
  }

  if (!cfg) return <div className="card">{error ? <ErrorNote text={error} /> : "Загрузка…"}</div>;
  return (
    <div className="card">
      <div className="row between">
        <h2 style={{ margin: 0 }}>Что входит в тарифы по дизайну: {cfg.on ? "включено" : "выключено"}</h2>
        <button type="button" className="secondary small" disabled={busy} onClick={() => void save({ ...cfg, on: !cfg.on })}>
          {cfg.on ? "Выключить" : "Включить"}
        </button>
      </div>
      <p className="muted">
        {cfg.on
          ? "Клиент видит на странице дизайна, сколько вариантов, картинок и роликов входит в его тариф и сколько осталось. Сверх лимита Мира не рисует — клиенту предлагается написать куратору. Администратор может дорисовать сверх лимита. Эти же числа показаны на странице /servis."
          : "Лимиты не проверяются и не показываются клиенту и на сайте. Остаётся только общий потолок расхода в «Нейросетях»."}
      </p>
      <p className="muted small">
        Вариант дизайна — стиль, в котором нарисована хотя бы одна комната. Картинка — одна комната (перерисовка после правок тоже
        считается). Ролик — видео-визуализация из контент-завода. Правка — клиент пишет Мире, что поменять, и вариант перерисовывается
        (картинки правки не тратят картинки). 0 — не входит в тариф. Купленные пакеты дизайна прибавляются к этим числам. Если в «Нейросетях» задан потолок картинок на
        объект за 30 дней, действует меньший из двух.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Тариф</th>
              <th>Вариантов дизайна</th>
              <th>Картинок комнат</th>
              <th>Видео-визуализаций</th>
              <th>Правок через Миру</th>
            </tr>
          </thead>
          <tbody>
            {cfg.tariffs.map((t) => (
              <tr key={t.code}>
                <td>{t.title}</td>
                {(["variants", "images", "videos", "revisions"] as const).map((k) => (
                  <td key={k}>
                    <input
                      type="number"
                      min={0}
                      max={k === "images" ? 1000 : 50}
                      value={t[k]}
                      onChange={(e) => set(t.code, k, e.target.value)}
                      style={{ width: 90 }}
                      aria-label={`${t.title}: ${k}`}
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="row" style={{ gap: 12 }}>
        <button type="button" disabled={busy} onClick={() => void save(cfg)}>
          {busy ? "Сохраняем…" : "Сохранить лимиты"}
        </button>
        {saved && <span className="muted">Сохранено</span>}
      </p>
      <div className="boxed">
        <div className="row between">
          <b>Собирать непринятые варианты в библиотеку контента: {cfg.library_on ? "включено" : "выключено"}</b>
          <button type="button" className="secondary small" disabled={busy} onClick={() => void save({ ...cfg, library_on: !cfg.library_on })}>
            {cfg.library_on ? "Выключить" : "Включить"}
          </button>
        </div>
        <p className="muted small" style={{ margin: "6px 0 0" }}>
          {cfg.library_on
            ? "Клиенту на странице дизайна показывается необязательная галочка согласия. Без неё ничего не собирается."
            : "Галочки у клиента нет, новые материалы не собираются. Уже собранное остаётся ниже."}
        </p>
      </div>
      <ErrorNote text={error} />
    </div>
  );
}

const PACK_NUMS: { key: "price_rub" | "variants" | "images" | "revisions" | "videos"; title: string; max: number }[] = [
  { key: "price_rub", title: "Цена, ₽", max: 1000000 },
  { key: "variants", title: "+ вариантов", max: 20 },
  { key: "images", title: "+ картинок", max: 300 },
  { key: "revisions", title: "+ правок", max: 20 },
  { key: "videos", title: "+ видео", max: 10 },
];

/** Пакеты дизайна: что клиент докупает к тарифу и почём. Включаются в «Функциях». */
function PacksCard() {
  const [cfg, setCfg] = useState<PacksCfg | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<PacksCfg>("/admin/design/packs")
      .then(setCfg)
      .catch((err) => setError(errorText(err)));
  }, []);

  function patch(i: number, p: Partial<Pack>) {
    if (!cfg) return;
    setCfg({ ...cfg, packs: cfg.packs.map((x, j) => (j === i ? { ...x, ...p } : x)) });
    setSaved(false);
  }

  function add() {
    if (!cfg) return;
    const n = cfg.packs.length + 1;
    setCfg({
      ...cfg,
      packs: [...cfg.packs, { key: `pack${n}`, title: "Новый пакет", about: "", price_rub: 1000, variants: 0, images: 0, revisions: 1, videos: 0, on: false }],
    });
  }

  async function save() {
    if (!cfg) return;
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      setCfg(await api<PacksCfg>("/admin/design/packs", { method: "PUT", body: { packs: cfg.packs } }));
      setSaved(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (!cfg) return <div className="card">{error ? <ErrorNote text={error} /> : "Загрузка…"}</div>;
  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>Пакеты дизайна: {cfg.packs_on ? "продаются" : "выключены"}</h2>
      <p className="muted">
        Клиент докупает пакет на странице дизайна, если вариантов, картинок или правок по тарифу не хватило. Оплата — счётом платформы, как
        выезды приёмщика; после оплаты пакет сразу прибавляется к лимитам объекта. Изменение цены не трогает уже купленные пакеты. Включить и
        выключить продажу пакетов и правки через Миру — вкладка «Функции».
      </p>
      <p className="muted small">
        Себестоимость для ориентира: картинка ≈ 25–30 ₽, одна правка (перерисовка 5–6 комнат) ≈ 180 ₽, видео — по тарифу контент-завода.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Продаётся</th>
              <th>Название и описание</th>
              {PACK_NUMS.map((n) => (
                <th key={n.key}>{n.title}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {cfg.packs.map((p, i) => (
              <tr key={i}>
                <td>
                  <input
                    type="checkbox"
                    checked={p.on}
                    onChange={(e) => patch(i, { on: e.target.checked })}
                    aria-label={`${p.title}: продаётся`}
                    style={{ width: 18, height: 18 }}
                  />
                </td>
                <td style={{ minWidth: 240 }}>
                  <input value={p.title} maxLength={60} onChange={(e) => patch(i, { title: e.target.value })} aria-label="Название" />
                  <textarea
                    rows={2}
                    maxLength={300}
                    value={p.about}
                    onChange={(e) => patch(i, { about: e.target.value })}
                    aria-label="Описание для клиента"
                    style={{ width: "100%", marginTop: 4 }}
                  />
                  <span className="muted small">код: {p.key}</span>
                </td>
                {PACK_NUMS.map((n) => (
                  <td key={n.key}>
                    <input
                      type="number"
                      min={n.key === "price_rub" ? 1 : 0}
                      max={n.max}
                      value={p[n.key]}
                      onChange={(e) => patch(i, { [n.key]: Math.max(0, Math.floor(Number(e.target.value) || 0)) })}
                      style={{ width: n.key === "price_rub" ? 100 : 70 }}
                      aria-label={`${p.title}: ${n.title}`}
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="row" style={{ gap: 12 }}>
        <button type="button" disabled={busy} onClick={() => void save()}>
          {busy ? "Сохраняем…" : "Сохранить пакеты"}
        </button>
        <button type="button" className="secondary" disabled={busy || cfg.packs.length >= 10} onClick={add}>
          Добавить пакет
        </button>
        {saved && <span className="muted">Сохранено</span>}
      </p>
      <ErrorNote text={error} />
      {cfg.purchases.length > 0 && (
        <details>
          <summary>Последние покупки ({cfg.purchases.length})</summary>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Дата</th>
                  <th>Объект</th>
                  <th>Пакет</th>
                  <th>Сумма</th>
                  <th>Статус</th>
                </tr>
              </thead>
              <tbody>
                {cfg.purchases.map((x) => (
                  <tr key={x.id}>
                    <td>{new Date(x.created_at).toLocaleDateString("ru-RU")}</td>
                    <td>
                      <a href={`/objects/${x.object_id}`}>{x.address}</a>
                    </td>
                    <td>{x.title}</td>
                    <td>{(x.price_minor / 100).toLocaleString("ru-RU")} ₽</td>
                    <td>{x.status === "paid" ? "оплачен" : x.status === "refunded" ? "возврат" : "не оплачен"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </div>
  );
}

function LibraryCard() {
  const [lib, setLib] = useState<Library | null>(null);
  const [filter, setFilter] = useState<Item["status"] | "">("new");
  const [picked, setPicked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    api<Library>(`/admin/content${filter ? `?status=${filter}` : ""}`)
      .then((l) => {
        setLib(l);
        setPicked([]);
        if (l.added) setNote(`Добавлено новых: ${l.added}`);
      })
      .catch((err) => setError(errorText(err)));
  }, [filter]);
  useEffect(load, [load]);

  async function act(fn: () => Promise<unknown>, done?: string) {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await fn();
      if (done) setNote(done);
      load();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }
  const mark = (status: "ok" | "excluded" | "new") =>
    act(() => api("/admin/content", { method: "PUT", body: { ids: picked, status } }));
  const toFactory = () =>
    act(
      () => api("/admin/content/factory", { method: "POST", body: { ids: picked } }),
      "Заказ ушёл в контент-завод. Готовый ролик появится во вкладке «Контент-завод».",
    );
  const zip = () =>
    act(
      () => download(`/admin/content/export${picked.length ? "?" + picked.map((i) => `ids=${i}`).join("&") : ""}`),
      "Архив скачан, материалы помечены «Использованы».",
    );

  const items = lib?.items ?? [];
  const pickedItems = items.filter((i) => picked.includes(i.id));
  const canFactory = pickedItems.length > 0 && pickedItems.length <= 4 && pickedItems.every((i) => i.kind === "image" && (i.status === "ok" || i.status === "used"));
  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>Библиотека контента для наших роликов</h2>
      <p className="muted">
        Картинки комнат и видео-визуализации, которые клиенты не приняли (поменяли отделку или стиль), — только от клиентов, давших
        отдельное согласие. Нейросеть рисует их по описанию отделки: без людей, надписей, плана и адреса. Сюда не попадают имя, телефон,
        адрес, названия комнат и суммы, а также проекты «Ремонт с душой» (там работает живой дизайнер). Отозвал клиент согласие — его
        неиспользованные материалы скрываются сами.
      </p>
      <p className="muted small">
        Перед использованием посмотрите каждый материал: на картинке не должно быть ничего, по чему можно узнать квартиру (вид из окна,
        необычная планировка, надписи). Сомневаетесь — «Убрать». В выгрузку и в завод идут только отмеченные «Подходит».
      </p>
      <div className="tabs" role="tablist" style={{ marginBottom: 12 }}>
        {(["new", "ok", "used", "excluded", "withdrawn"] as const).map((s) => (
          <button key={s} type="button" role="tab" aria-selected={filter === s} className={filter === s ? "tab active" : "tab"} onClick={() => setFilter(s)}>
            {STATUS[s]} ({lib?.counts[s] ?? 0})
          </button>
        ))}
      </div>
      <div className="row" style={{ gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
        <button type="button" className="small" disabled={busy || picked.length === 0} onClick={() => void mark("ok")}>
          Подходит
        </button>
        <button type="button" className="secondary small" disabled={busy || picked.length === 0} onClick={() => void mark("excluded")}>
          Убрать
        </button>
        {filter === "excluded" && (
          <button type="button" className="secondary small" disabled={busy || picked.length === 0} onClick={() => void mark("new")}>
            Вернуть в новые
          </button>
        )}
        <button type="button" className="secondary small" disabled={busy || (picked.length === 0 && (lib?.counts.ok ?? 0) === 0)} onClick={() => void zip()}>
          {picked.length ? "Скачать выбранные (ZIP)" : "Скачать все «Подходит» (ZIP)"}
        </button>
        <button type="button" className="secondary small" disabled={busy || !canFactory} onClick={() => void toFactory()} title="От 1 до 4 картинок с отметкой «Подходит»">
          Ролик в контент-заводе из выбранных
        </button>
        <span className="muted small">Выбрано: {picked.length}</span>
      </div>
      {note && <p className="small">{note}</p>}
      <ErrorNote text={error} />
      {lib && items.length === 0 && (
        <p className="muted">
          {filter === "new"
            ? "Новых материалов нет. Они появляются, когда клиент с согласием меняет отделку или стиль после картинок."
            : "Здесь пока пусто."}
        </p>
      )}
      <div className="content-grid">
        {items.map((i) => (
          <label key={i.id} className={picked.includes(i.id) ? "content-item picked" : "content-item"}>
            {i.url && i.kind === "image" && <img src={i.url} alt={`${STYLE[i.style ?? ""] ?? i.style ?? ""}, ${ROOM[i.room_type ?? ""] ?? i.room_type ?? ""}`} loading="lazy" />}
            {i.url && i.kind === "video" && <video src={i.url} controls preload="none" />}
            {!i.url && <div className="content-empty muted small">Скрыто: согласие отозвано</div>}
            <span className="row" style={{ gap: 6, alignItems: "center" }}>
              {i.status !== "withdrawn" && <input type="checkbox" checked={picked.includes(i.id)} onChange={() => toggle(i.id)} style={{ width: 18, height: 18, flex: "none", margin: 0 }} />}
              <span className="small">
                <b>{i.kind === "video" ? "Ролик" : (ROOM[i.room_type ?? ""] ?? "комната")}</b> · {STYLE[i.style ?? ""] ?? i.style ?? "—"}
              </span>
            </span>
            <span className="muted small">
              {STATUS[i.status]}
              {i.used_in ? ` · ${i.used_in.startsWith("zip") ? "выгружено" : "в заводе"}` : ""} · согласие {i.consent_version}
            </span>
          </label>
        ))}
      </div>
    </div>
  );
}
