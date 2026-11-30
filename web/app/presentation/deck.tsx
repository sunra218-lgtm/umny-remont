"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import {
  calculate,
  dealSecurity,
  homeSecurity,
  offerPillars,
  pains,
  priceReasons,
  processSteps,
  range,
  site,
  type CalcInput,
} from "@/data/site";

import { Logo } from "../(site)/_ui/chrome";
import { Icon } from "../(site)/_ui/icons";

const EXAMPLE: CalcInput = { area: 60, tier: "comfort", object: "new", options: ["design", "security", "expert"] };

type Slide = { id: string; title: string; light?: boolean; body: ReactNode };

function Points({ items }: { items: string[] }) {
  return (
    <ul className="list deck-list">
      {items.map((t) => (
        <li key={t}>
          <Icon name="check" />
          {t}
        </li>
      ))}
    </ul>
  );
}

function slides(): Slide[] {
  const ex = calculate(EXAMPLE);
  const c = site.contacts;
  const pillar = (key: string) => offerPillars.find((p) => p.key === key)!;
  const pillarSlide = (key: string, n: number): Slide => {
    const p = pillar(key);
    return {
      id: key,
      title: p.title,
      light: n % 2 === 0,
      body: (
        <div className="deck-two">
          <div>
            <span className="eyebrow">
              {String(n).padStart(2, "0")} из 05 · {p.title}
            </span>
            <h2>{p.lead}</h2>
          </div>
          <Points items={p.points} />
        </div>
      ),
    };
  };
  return [
    {
      id: "start",
      title: "Начало",
      body: (
        <div className="deck-title">
          <span className="live">
            <span className="dot" /> {site.region}
          </span>
          <h1>
            {site.slogan}.<br />
            <span className="gold">Платите только за принятое.</span>
          </h1>
          <p className="lead">Ремонт под ключ: дизайн, материалы, прораб, помощник и безопасность — один договор и один личный кабинет.</p>
          <p className="deck-hint">
            <Icon name="arrow" /> Листайте вправо или нажимайте стрелки
          </p>
        </div>
      ),
    },
    {
      id: "pains",
      title: "Почему ремонт пугает",
      light: true,
      body: (
        <>
          <span className="eyebrow">Почему ремонт пугает</span>
          <h2>Четыре страха, которые мы убрали устройством процесса</h2>
          <div className="deck-grid">
            {pains.map((p) => (
              <div key={p.title} className="pain">
                <h3>{p.title}</h3>
                <p>{p.text}</p>
              </div>
            ))}
          </div>
        </>
      ),
    },
    {
      id: "all",
      title: "Всё в одном месте",
      body: (
        <>
          <span className="eyebrow">Что вы получаете</span>
          <h2>Пять опор ремонта — в одном месте</h2>
          <div className="deck-pillars">
            {offerPillars.map((p, i) => (
              <div key={p.key} className="card">
                <span className="icon">
                  <Icon name={p.icon} />
                </span>
                <small className="mono muted">{String(i + 1).padStart(2, "0")}</small>
                <h3>{p.title}</h3>
                <p>{p.lead}</p>
              </div>
            ))}
          </div>
        </>
      ),
    },
    pillarSlide("design", 1),
    pillarSlide("materials", 2),
    pillarSlide("team", 3),
    pillarSlide("helper", 4),
    {
      id: "deal",
      title: "Безопасная сделка",
      body: (
        <div className="deck-two">
          <div>
            <span className="eyebrow">05 из 05 · Безопасность денег</span>
            <h2>Безопасная сделка на всё время ремонта</h2>
            <p className="lead">Деньги этапа лежат в резерве в банке. Подрядчик видит, что они есть, но получает их только после приёмки.</p>
          </div>
          <Points items={dealSecurity} />
        </div>
      ),
    },
    {
      id: "home",
      title: "Безопасность дома",
      light: true,
      body: (
        <>
          <span className="eyebrow">05 из 05 · Безопасность дома</span>
          <h2>Системы безопасности — прямо в проекте ремонта</h2>
          <div className="deck-grid three">
            {homeSecurity.map((h) => (
              <div key={h.title} className="sec-item">
                <span className="icon">
                  <Icon name={h.icon} />
                </span>
                <div>
                  <b>{h.title}</b>
                  <p>{h.text}</p>
                </div>
              </div>
            ))}
          </div>
          <p className="fn-note">
            Добавляются галочкой в дизайн-проекте и попадают в смету. Кабели и краны прокладываем до отделки — потом ничего не
            штробим.
          </p>
        </>
      ),
    },
    {
      id: "steps",
      title: "Как идёт ремонт",
      body: (
        <>
          <span className="eyebrow">Как идёт ремонт</span>
          <h2>Семь шагов от идеи до новоселья</h2>
          <ol className="deck-steps">
            {processSteps.map((s) => (
              <li key={s.n}>
                <b className="mono">{s.n}</b>
                <div>
                  <h3>{s.title}</h3>
                  <p>{s.text}</p>
                </div>
              </li>
            ))}
          </ol>
        </>
      ),
    },
    {
      id: "price",
      title: "Прозрачная цена",
      light: true,
      body: (
        <>
          <span className="eyebrow">Прозрачная цена</span>
          <h2>Лучшая цена* из предложений проверенных бригад</h2>
          <div className="deck-grid">
            {priceReasons.map((r) => (
              <div key={r.title} className="pain good">
                <h3>{r.title}</h3>
                <p>{r.text}</p>
              </div>
            ))}
          </div>
          <p className="fn-note">* {site.priceFootnote}</p>
        </>
      ),
    },
    {
      id: "example",
      title: "Пример расчёта",
      body: (
        <div className="deck-two">
          <div>
            <span className="eyebrow">Пример расчёта</span>
            <h2>Новостройка 60 м², «Комфорт»</h2>
            <p className="lead">С дизайн-проектом, системами безопасности и экспертом на приёмке каждого этапа.</p>
          </div>
          <div className="card deck-calc">
            <div className="kv">
              <span>Ориентир под ключ</span>
              <b>{range(ex.low, ex.high)}</b>
            </div>
            <div className="kv">
              <span>Срок</span>
              <b>≈ {ex.days} дн.</b>
            </div>
            <p className="muted">
              Предварительный расчёт калькулятором сайта, не оферта. Точную смету даёт инженер после замера.
            </p>
            <Link href="/#calc" className="btn btn-ghost" data-cta="deck-calc">
              Посчитать свою квартиру
            </Link>
          </div>
        </div>
      ),
    },
    {
      id: "next",
      title: "Первый шаг",
      light: true,
      body: (
        <div className="deck-title">
          <span className="eyebrow">Первый шаг</span>
          <h2>Закажите выезд эксперта</h2>
          <p className="lead">Замер, осмотр стен и инженерии, разбор планировки и предварительная смета. Договор — только по вашему решению.</p>
          <div className="cta-row">
            <Link href="/#zayavka" className="btn btn-gold" data-cta="deck-lead">
              Записаться на замер
            </Link>
            {c.phone && (
              <a href={`tel:${c.phone.replace(/[^+\d]/g, "")}`} className="btn btn-ghost" data-cta="deck-phone">
                {c.phone}
              </a>
            )}
          </div>
          <p className="deck-contacts">
            {c.telegram && <a href={c.telegram}>Telegram</a>}
            {c.whatsapp && <a href={c.whatsapp}>WhatsApp</a>}
            {c.email && <a href={`mailto:${c.email}`}>{c.email}</a>}
          </p>
        </div>
      ),
    },
  ];
}

/** Листаемая презентация: свайп на телефоне, стрелки и клавиатура на компьютере, ссылка на слайд в адресе. */
export function Deck() {
  const list = slides();
  const track = useRef<HTMLDivElement>(null);
  const [cur, setCur] = useState(0);
  const [shared, setShared] = useState<string | null>(null);

  const go = useCallback((i: number) => {
    const el = track.current;
    if (!el) return;
    const n = Math.max(0, Math.min(i, el.children.length - 1));
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollTo({ left: n * el.clientWidth, behavior: reduce ? "auto" : "smooth" });
  }, []);

  // Открыли по ссылке на слайд (#5) — сразу туда.
  useEffect(() => {
    const n = Number(window.location.hash.replace("#", ""));
    if (n > 1 && track.current) track.current.scrollLeft = (n - 1) * track.current.clientWidth;
  }, []);

  useEffect(() => {
    const el = track.current;
    if (!el) return;
    let t = 0;
    const onScroll = () => {
      cancelAnimationFrame(t);
      t = requestAnimationFrame(() => {
        const n = Math.round(el.scrollLeft / Math.max(1, el.clientWidth));
        setCur(n);
        const hash = n ? `#${n + 1}` : "";
        if (window.location.hash !== hash) history.replaceState(null, "", hash || window.location.pathname);
      });
    };
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => el.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLElement && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
      if (e.key === "ArrowRight" || e.key === "PageDown" || (e.key === " " && !e.shiftKey)) {
        e.preventDefault();
        go(cur + 1);
      } else if (e.key === "ArrowLeft" || e.key === "PageUp") {
        e.preventDefault();
        go(cur - 1);
      } else if (e.key === "Home") go(0);
      else if (e.key === "End") go(list.length - 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [cur, go, list.length]);

  async function share() {
    const url = `${window.location.origin}/presentation`;
    const data = { title: `${site.brand} — презентация`, text: `${site.slogan}. Посмотрите, что входит в ремонт под ключ:`, url };
    try {
      if (navigator.share) {
        await navigator.share(data);
        return;
      }
      await navigator.clipboard.writeText(url);
      setShared("Ссылка скопирована");
    } catch (err) {
      if ((err as Error)?.name === "AbortError") return;
      setShared(url);
    }
    setTimeout(() => setShared(null), 4000);
  }

  return (
    <div className="deck">
      <header className="deck-bar">
        <Link href="/" className="logo" aria-label={`${site.brand} — на сайт`}>
          <Logo />
        </Link>
        <span className="deck-count mono" aria-live="polite">
          {cur + 1} / {list.length}
        </span>
        <button type="button" className="btn btn-ghost btn-sm" onClick={share} data-cta="deck-share">
          <Icon name="share" /> Поделиться
        </button>
        <div className="deck-progress" aria-hidden="true">
          <i style={{ width: `${((cur + 1) / list.length) * 100}%` }} />
        </div>
      </header>
      {shared && (
        <p className="deck-toast" role="status">
          {shared}
        </p>
      )}
      <div className="deck-track" ref={track} tabIndex={-1}>
        {list.map((s, i) => (
          <section
            key={s.id}
            className={`deck-slide${s.light ? " light" : ""}`}
            aria-roledescription="слайд"
            aria-label={`${i + 1} из ${list.length}: ${s.title}`}
          >
            <div className="wrap deck-inner">{s.body}</div>
          </section>
        ))}
      </div>
      <nav className="deck-nav" aria-label="Слайды">
        <button type="button" onClick={() => go(cur - 1)} disabled={cur === 0} aria-label="Предыдущий слайд">
          <Icon name="arrow" style={{ transform: "rotate(180deg)" }} />
        </button>
        <div className="deck-dots">
          {list.map((s, i) => (
            <button
              key={s.id}
              type="button"
              className={i === cur ? "on" : undefined}
              aria-label={`Слайд ${i + 1}: ${s.title}`}
              aria-current={i === cur ? "step" : undefined}
              onClick={() => go(i)}
            />
          ))}
        </div>
        <button type="button" onClick={() => go(cur + 1)} disabled={cur === list.length - 1} aria-label="Следующий слайд">
          <Icon name="arrow" />
        </button>
      </nav>
    </div>
  );
}
