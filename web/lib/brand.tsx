"use client";

import { useEffect } from "react";

import { DEFAULT_BRAND, isBrand, type BrandKey } from "@/data/brands";

const STORAGE_KEY = "brand";

/** Включает стиль на странице: атрибут data-brand (цвета, шрифт, логотип) и иконку вкладки. */
export function applyBrand(key: BrandKey) {
  document.documentElement.dataset.brand = key;
  document.querySelectorAll<HTMLLinkElement>('link[rel="icon"]').forEach((l) => (l.href = `/brand/${key}/app-icon.svg`));
  try {
    localStorage.setItem(STORAGE_KEY, key);
  } catch {
    // без localStorage стиль всё равно придёт с сервера при следующем открытии
  }
}

/**
 * Выполняется до отрисовки: берёт стиль, который был в прошлый раз, чтобы страница
 * не мигала чужими цветами, пока придёт ответ сервера.
 */
export const brandBootScript = `try{var b=localStorage.getItem("${STORAGE_KEY}");if(/^(ma|tide|titanium|faza|storony)$/.test(b)){document.documentElement.setAttribute("data-brand",b);var l=document.querySelector('link[rel="icon"]');if(l)l.href="/brand/"+b+"/app-icon.svg"}}catch(e){}`;

/** Узнаёт у сервера, какой стиль включил администратор, и применяет его. */
export function BrandSync() {
  useEffect(() => {
    let alive = true;
    fetch("/api/v1/site/settings", { headers: { Accept: "application/json" } })
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { brand?: unknown } | null) => {
        if (alive && d && isBrand(d.brand)) applyBrand(d.brand);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);
  return null;
}

export { DEFAULT_BRAND };
