"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { site } from "@/data/site";
import { useAuth } from "@/lib/auth";

import { Icon } from "./icons";

const NAV = [
  { href: "/", label: "Заказчикам" },
  { href: "/builders", label: "Строителям" },
  { href: "/partners", label: "Партнёрам" },
  { href: "/investors", label: "Инвесторам" },
];

/** Логотип: знак + название. Новый фирменный стиль меняется здесь и в теме site.css. */
export function Logo() {
  return (
    <>
      <span className="logo-mark" aria-hidden="true">
        {site.logoMark}
      </span>
      {site.brand}
    </>
  );
}

export function SiteHeader() {
  const pathname = usePathname();
  const { me } = useAuth();
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [pathname]);
  const nav = site.marketplaceUrl ? [...NAV.slice(0, 1), { href: site.marketplaceUrl, label: "Маркетплейс" }, ...NAV.slice(1)] : NAV;
  const cabinet = me ? (me.is_platform_admin ? "/admin" : "/objects") : "/login";
  return (
    <header className="s-header">
      <div className="wrap">
        <Link href="/" className="logo" aria-label={`${site.brand} — на главную`}>
          <Logo />
        </Link>
        <nav className={open ? "s-nav open" : "s-nav"} aria-label="Разделы сайта">
          {nav.map((n) => (
            <Link key={n.href} href={n.href} aria-current={pathname === n.href ? "page" : undefined}>
              {n.label}
            </Link>
          ))}
          {open && <Link href={cabinet}>{me ? "Мой кабинет" : "Войти"}</Link>}
        </nav>
        <Link href={cabinet} className="btn btn-ghost btn-sm s-login" data-cta="header-login">
          {me ? "Мой кабинет" : "Войти"}
        </Link>
        <button type="button" className="s-burger" aria-label={open ? "Закрыть меню" : "Открыть меню"} aria-expanded={open} onClick={() => setOpen((v) => !v)}>
          <Icon name={open ? "x" : "menu"} />
        </button>
      </div>
    </header>
  );
}

export function SiteFooter() {
  const c = site.contacts;
  return (
    <footer className="s-footer">
      <div className="wrap">
        <div className="foot">
          <div>
            <div className="logo" style={{ marginBottom: 12 }}>
              <Logo />
            </div>
            <p>
              {site.slogan}. {site.subSlogan}.
            </p>
            <p style={{ marginTop: 8 }}>{site.region}</p>
          </div>
          <div>
            <h4>Сайт</h4>
            {NAV.map((n) => (
              <Link key={n.href} href={n.href}>
                {n.label}
              </Link>
            ))}
          </div>
          <div>
            <h4>Кабинет</h4>
            <Link href="/login">Войти</Link>
            <Link href="/legal/personal-data">Персональные данные</Link>
          </div>
          <div>
            <h4>Связаться</h4>
            {c.phone && <a href={`tel:${c.phone.replace(/[^+\d]/g, "")}`}>{c.phone}</a>}
            {c.telegram && <a href={c.telegram}>Telegram</a>}
            {c.whatsapp && <a href={c.whatsapp}>WhatsApp</a>}
            {c.email && <a href={`mailto:${c.email}`}>{c.email}</a>}
            <a href="#zayavka">Оставить заявку</a>
          </div>
        </div>
        <p className="disclaimer">
          Цены и сроки на сайте — предварительный расчёт, не публичная оферта. Точную смету даёт инженер после замера, условия
          фиксируются в договоре. Демонстрационные экраны показывают, как работает платформа, на примерных данных.
        </p>
      </div>
    </footer>
  );
}

/** Нижняя панель на телефоне: появляется, когда первый экран прокручен. */
export function MobileBar({ children }: { children: ReactNode }) {
  const [show, setShow] = useState(false);
  useEffect(() => {
    const onScroll = () => setShow(window.scrollY > 520);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return <div className={show ? "m-bar show" : "m-bar"}>{children}</div>;
}

/** Плавное появление блоков с классом .reveal при прокрутке. */
export function RevealObserver() {
  const pathname = usePathname();
  useEffect(() => {
    const els = Array.from(document.querySelectorAll<HTMLElement>(".site .reveal:not(.in)"));
    if (!("IntersectionObserver" in window)) {
      els.forEach((el) => el.classList.add("in"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.add("in");
            io.unobserve(e.target);
          }
        }
      },
      { rootMargin: "0px 0px -8% 0px", threshold: 0.08 },
    );
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [pathname]);
  return null;
}

export function scrollToId(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
}
