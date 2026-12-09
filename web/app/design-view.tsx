"use client";

import { useEffect, useState, type ReactNode } from "react";

import { qty } from "@/lib/format";

import { mainRenders, type DesignInfo, type DesignMaterial, type DesignProject } from "./design";

/**
 * Шаг дизайн-проекта, который сворачивается. В свёрнутом виде видно главное одной строкой
 * (стиль, площадь, стоимость), поэтому длинная страница читается как оглавление.
 */
export function Step({
  num,
  title,
  summary,
  done,
  open,
  onToggle,
  children,
  id,
}: {
  num?: number;
  title: string;
  summary?: ReactNode;
  done?: boolean;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
  id?: string;
}) {
  const bodyId = `step-${id ?? title}`;
  return (
    <section className={`card step${open ? " open" : ""}`} id={id}>
      <button type="button" className="step-head" aria-expanded={open} aria-controls={bodyId} onClick={onToggle}>
        <span className={`step-num${done ? " done" : ""}`} aria-hidden="true">
          {done ? "✓" : num ?? "•"}
        </span>
        <span className="step-title">
          <b>{title}</b>
          {summary && !open && <span className="muted small step-summary">{summary}</span>}
        </span>
        <span className="step-chevron" aria-hidden="true" />
      </button>
      {open && (
        <div className="step-body" id={bodyId}>
          {children}
        </div>
      )}
    </section>
  );
}

/** Какие шаги открыты: по умолчанию текущий, дальше — как оставил клиент (в этом браузере). */
export function useOpenSteps(objectId: string, defaults: string[]) {
  const key = `design-steps:${objectId}`;
  const [open, setOpen] = useState<Set<string>>(() => new Set(defaults));
  const [touched, setTouched] = useState(false);
  useEffect(() => {
    try {
      const raw = localStorage.getItem(key);
      if (raw) {
        setOpen(new Set(JSON.parse(raw) as string[]));
        setTouched(true);
      }
    } catch {
      /* без памяти тоже работает */
    }
  }, [key]);
  // Пока клиент сам ничего не сворачивал, открытый шаг следует за прогрессом проекта.
  const defaultsKey = defaults.join(",");
  useEffect(() => {
    if (!touched) setOpen(new Set(defaultsKey.split(",").filter(Boolean)));
  }, [defaultsKey, touched]);

  function save(next: Set<string>) {
    setOpen(next);
    setTouched(true);
    try {
      localStorage.setItem(key, JSON.stringify([...next]));
    } catch {
      /* ничего страшного */
    }
  }
  return {
    isOpen: (s: string) => open.has(s),
    toggle: (s: string) => {
      const next = new Set(open);
      if (next.has(s)) next.delete(s);
      else next.add(s);
      save(next);
    },
    show: (s: string) => {
      if (!open.has(s)) save(new Set(open).add(s));
    },
    setAll: (all: string[]) => save(new Set(all)),
  };
}

/** Вкладки «Проект» и «Просмотр». Выбор живёт в адресе (#view), чтобы ссылкой можно было поделиться. */
export function useDesignTab(): ["project" | "view", (t: "project" | "view") => void] {
  const [tab, setTab] = useState<"project" | "view">("project");
  useEffect(() => {
    const sync = () => setTab(location.hash === "#view" ? "view" : "project");
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  function go(t: "project" | "view") {
    setTab(t);
    history.replaceState(null, "", t === "view" ? "#view" : location.pathname + location.search);
    window.scrollTo({ top: 0 });
  }
  return [tab, go];
}

export function DesignTabs({ tab, onTab, pictures }: { tab: "project" | "view"; onTab: (t: "project" | "view") => void; pictures: number }) {
  return (
    <div className="design-tabs" role="tablist" aria-label="Дизайн-проект">
      <button type="button" role="tab" aria-selected={tab === "project"} onClick={() => onTab("project")}>
        Проект
      </button>
      <button type="button" role="tab" aria-selected={tab === "view"} onClick={() => onTab("view")}>
        Просмотр{pictures > 0 && <span className="tab-count">{pictures}</span>}
      </button>
    </div>
  );
}

/**
 * Просмотр: картинки комнат крупно, листание стрелками и свайпом, под картинкой — что в комнате,
 * ниже — ролик. Здесь клиент «гуляет» по будущей квартире, не отвлекаясь на таблицы.
 */
export function DesignViewer({
  info,
  project,
  materials,
  busy,
  onDraw,
  onDrawAll,
  onVideo,
  onEdit,
}: {
  info: DesignInfo;
  project: DesignProject;
  materials: Map<string, DesignMaterial>;
  busy: boolean;
  onDraw: (roomKey: string, view?: string) => void;
  onDrawAll: () => void;
  onVideo: () => void;
  onEdit: (roomKey: string) => void;
}) {
  const main = mainRenders(project);
  const byRoom = new Map(main.map((r) => [r.room_key, r]));
  const shots = project.rooms.filter((r) => byRoom.get(r.key)?.url);
  const [i, setI] = useState(0);
  const cur = shots[Math.min(i, Math.max(0, shots.length - 1))];
  const n = shots.length;
  const prev = () => setI((x) => (x - 1 + n) % n);
  const next = () => setI((x) => (x + 1) % n);

  useEffect(() => {
    if (n < 2) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName)) return;
      if (e.key === "ArrowLeft") setI((x) => (x - 1 + n) % n);
      if (e.key === "ArrowRight") setI((x) => (x + 1) % n);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [n]);

  const [touchX, setTouchX] = useState<number | null>(null);
  const missing = project.rooms.filter((r) => !byRoom.get(r.key)?.url);
  // «Нарисовать все» рисует и комнаты со старой картинкой — их тоже считаем, чтобы цифра была честной.
  const toDraw = project.rooms.filter((r) => {
    const x = byRoom.get(r.key);
    return !x || x.stale || x.status === "failed";
  }).length;
  const drawing = new Set(
    main.filter((r) => r.status === "queued" || r.status === "running").map((r) => r.room_key),
  );
  // Дополнительные ракурсы текущей комнаты: от окна, от двери, из угла, крупный план.
  const [view, setView] = useState("main");
  useEffect(() => setView("main"), [cur?.key]);
  const extra = cur ? project.renders.filter((r) => r.room_key === cur.key && (r.view ?? "main") !== "main") : [];
  const extraBy = new Map(extra.map((r) => [r.view as string, r]));
  const shown = (view !== "main" && extraBy.get(view)?.url) || byRoom.get(cur?.key ?? "")?.url;
  const curMain = cur ? byRoom.get(cur.key) : undefined;
  const canMoreViews =
    !!info.extra_views && info.renderer && project.can_edit && !!curMain?.url && !curMain.stale && curMain.status === "done";
  const views = Object.entries(info.views ?? {}).filter(([k]) => k !== "main");

  return (
    <>
      <section className="card viewer">
        {cur ? (
          <>
            <div
              className="viewer-stage"
              onTouchStart={(e) => setTouchX(e.touches[0].clientX)}
              onTouchEnd={(e) => {
                if (touchX === null) return;
                const dx = e.changedTouches[0].clientX - touchX;
                if (Math.abs(dx) > 40) (dx > 0 ? prev : next)();
                setTouchX(null);
              }}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={shown as string} alt={`Как может выглядеть: ${cur.name}`} />
              {n > 1 && (
                <>
                  <button type="button" className="viewer-nav prev" aria-label="Предыдущая комната" onClick={prev}>
                    ‹
                  </button>
                  <button type="button" className="viewer-nav next" aria-label="Следующая комната" onClick={next}>
                    ›
                  </button>
                </>
              )}
            </div>
            <div className="viewer-caption">
              <div>
                <h2 style={{ margin: 0 }}>
                  {cur.name} <span className="muted small">{qty(cur.area)} м²</span>
                </h2>
                {(extra.length > 0 || canMoreViews) && (
                  <div className="viewer-views small" role="group" aria-label="Ракурсы комнаты">
                    <button type="button" className={view === "main" ? "on" : ""} onClick={() => setView("main")}>
                      {info.views?.main ?? "Общий вид"}
                    </button>
                    {views.map(([k, title]) => {
                      const r = extraBy.get(k);
                      if (r?.url && !r.stale)
                        return (
                          <button key={k} type="button" className={view === k ? "on" : ""} onClick={() => setView(k)}>
                            {title}
                          </button>
                        );
                      if (r && (r.status === "queued" || r.status === "running"))
                        return (
                          <span key={k} className="badge">
                            {title}: рисуем…
                          </span>
                        );
                      if (!canMoreViews) return null;
                      return (
                        <button key={k} type="button" className="add" disabled={busy} onClick={() => onDraw(cur.key, k)}>
                          + {title}
                        </button>
                      );
                    })}
                  </div>
                )}
                {canMoreViews && views.some(([k]) => !extraBy.get(k)?.url || extraBy.get(k)?.stale) && (
                  <p className="muted small">Хотите посмотреть комнату с другой стороны? Каждый ракурс — одна картинка по тарифу.</p>
                )}
                {byRoom.get(cur.key)?.by_photo && (
                  <p className="muted small">Нарисовано по фото выбранных товаров: пол, стены и двери как в магазине.</p>
                )}
                {byRoom.get(cur.key)?.stale && (
                  <p className="muted small">
                    Картинка нарисована до ваших последних правок.{" "}
                    {info.renderer && project.can_edit && !drawing.has(cur.key) && (
                      <button type="button" className="link" disabled={busy} onClick={() => onDraw(cur.key)}>
                        Нарисовать заново
                      </button>
                    )}
                    {drawing.has(cur.key) && "Рисуем новую…"}
                  </p>
                )}
                <ul className="viewer-finish small">
                  {Object.entries(project.selections[cur.key] ?? {}).map(([slot, mid]) => {
                    const m = materials.get(mid);
                    return m ? (
                      <li key={slot}>
                        <span className="swatch" style={{ background: m.color }} aria-hidden="true" />
                        <span className="muted">{info.slots[slot]}:</span> {m.title}
                      </li>
                    ) : null;
                  })}
                </ul>
              </div>
              <div className="row">
                {project.can_edit && (
                  <button type="button" className="secondary small" onClick={() => onEdit(cur.key)}>
                    Изменить отделку
                  </button>
                )}
                {n > 1 && (
                  <span className="muted small">
                    {Math.min(i, n - 1) + 1} из {n}
                  </span>
                )}
              </div>
            </div>
            {n > 1 && (
              <div className="viewer-thumbs" role="list">
                {shots.map((r, k) => (
                  <button
                    key={r.key}
                    type="button"
                    role="listitem"
                    className={k === Math.min(i, n - 1) ? "on" : ""}
                    aria-label={r.name}
                    onClick={() => setI(k)}
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={byRoom.get(r.key)?.url as string} alt="" loading="lazy" />
                    <span className="small">{r.name}</span>
                  </button>
                ))}
              </div>
            )}
          </>
        ) : (
          <div className="viewer-empty">
            <h2>Здесь будут ваши комнаты</h2>
            <p className="muted">
              {info.renderer
                ? "Нарисуйте комнату, и здесь появится картинка, как она будет выглядеть с выбранной отделкой."
                : "Фотореалистичные картинки появятся, когда подключим нейросеть. Пока комнаты показаны схемой во вкладке «Проект»."}
            </p>
          </div>
        )}
        {info.renderer && project.can_edit && missing.length > 0 && (
          <div className="viewer-missing">
            <p className="small muted">Ещё не нарисованы. Каждая картинка платная, поэтому рисуем по одной, обычно 1–2 минуты:</p>
            <div className="row">
              {missing.map((r) =>
                drawing.has(r.key) ? (
                  <span key={r.key} className="badge">
                    {r.name}: рисуем…
                  </span>
                ) : (
                  <button key={r.key} type="button" className="secondary small" disabled={busy} onClick={() => onDraw(r.key)}>
                    Нарисовать: {r.name}
                  </button>
                ),
              )}
              {toDraw > 1 && drawing.size === 0 && (
                <button type="button" className="link" disabled={busy} onClick={onDrawAll}>
                  Нарисовать все сразу: {toDraw} {toDraw < 5 ? "картинки" : "картинок"}
                </button>
              )}
            </div>
          </div>
        )}
      </section>

      <section className="card">
        <h2>Ролик «как это будет выглядеть»</h2>
        {project.video_url ? (
          <video className="design-video" src={project.video_url} controls preload="metadata" />
        ) : info.video ? (
          <>
            <p className="muted">
              {project.video_status === "processing"
                ? "Ролик готовится — обычно это занимает несколько часов. Мы покажем его здесь."
                : project.video_status === "failed"
                  ? "Ролик не получился, попробуйте заказать ещё раз."
                  : "Короткий ролик-прогулка по квартире с выбранной отделкой."}
            </p>
            {project.can_edit && project.video_status !== "processing" && (
              <button type="button" className="primary" disabled={busy} onClick={onVideo}>
                Заказать ролик
              </button>
            )}
          </>
        ) : (
          <p className="muted">Ролик появится здесь, когда подключим видеосервис.</p>
        )}
      </section>
    </>
  );
}
