"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { site } from "@/data/site";

const KEY = "moonra-cookie-choice"; // "yes" | "no" — выбор посетителя, тоже техническая запись

/** Загружает Яндекс Метрику только после «Разрешить» (152-ФЗ: согласие на аналитические cookie). */
function loadMetrika(id: string) {
  if (document.getElementById("ym-tag")) return;
  const w = window as unknown as { ym?: (...a: unknown[]) => void } & Record<string, unknown>;
  const q: unknown[] = [];
  w.ym = (...a: unknown[]) => void q.push(a);
  (w.ym as unknown as { a: unknown[]; l: number }).a = q;
  (w.ym as unknown as { l: number }).l = Date.now();
  const s = document.createElement("script");
  s.id = "ym-tag";
  s.async = true;
  s.src = "https://mc.yandex.ru/metrika/tag.js";
  document.head.appendChild(s);
  w.ym(Number(id), "init", { clickmap: true, trackLinks: true, accurateTrackBounce: true, webvisor: false });
}

/**
 * Окно о cookie. Пока в data/site.ts нет yandexMetrikaId, ничего не показывает: технические cookie
 * согласия не требуют. Появится счётчик — появится окно с выбором «Разрешить / Только необходимые».
 */
export function CookieConsent() {
  const id = site.yandexMetrikaId;
  const [choice, setChoice] = useState<string | null | undefined>(undefined);

  useEffect(() => {
    if (!id) return;
    const saved = localStorage.getItem(KEY);
    setChoice(saved);
    if (saved === "yes") loadMetrika(id);
  }, [id]);

  if (!id || choice !== null) return null;

  const decide = (v: "yes" | "no") => {
    localStorage.setItem(KEY, v);
    setChoice(v);
    if (v === "yes") loadMetrika(id);
  };

  return (
    <div className="cookie-bar" role="dialog" aria-label="Файлы cookie">
      <p>
        Мы используем технические cookie, без них сайт не работает. С вашего разрешения включим Яндекс Метрику, чтобы понимать,
        какие страницы полезны. Подробнее — в <Link href="/legal/personal-data">политике</Link>.
      </p>
      <div className="cookie-actions">
        <button type="button" className="btn btn-gold btn-sm" onClick={() => decide("yes")}>
          Разрешить
        </button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => decide("no")}>
          Только необходимые
        </button>
      </div>
    </div>
  );
}
