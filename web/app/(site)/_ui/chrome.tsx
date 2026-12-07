"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { site } from "@/data/site";
import { useAuth } from "@/lib/auth";

import { Icon } from "./icons";
import { useServisPage } from "./servis-link";

const NAV = [
  { href: "/", label: "Заказчикам" },
  { href: "/nadzor", label: "Надзор" },
  { href: "/builders", label: "Строителям" },
  { href: "/partners", label: "Партнёрам" },
  { href: "/investors", label: "Инвесторам" },
];

/** Логотип включённого фирменного стиля (файл задаёт app/brands.css). Шапка и подвал сайта тёмные. */
export function Logo() {
  return <span className="brand-logo on-dark" role="img" aria-label={site.brand} />;
}

export function SiteHeader() {
  const pathname = usePathname();
  const { me } = useAuth();
  const [open, setOpen] = useState(false);
  const servis = useServisPage();
  useEffect(() => setOpen(false), [pathname]);
  const extra = [
    ...(servis ? [{ href: "/servis", label: "Тарифы" }] : []),
    ...(site.marketplaceUrl ? [{ href: site.marketplaceUrl, label: "Маркетплейс" }] : []),
  ];
  const nav = [...NAV.slice(0, 1), ...extra, ...NAV.slice(1)];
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
          {open && <a href={cabinet}>{me ? "Мой кабинет" : "Войти"}</a>}
        </nav>
        <a href={cabinet} className="btn btn-ghost btn-sm s-login" data-cta="header-login">
          {me ? "Мой кабинет" : "Войти"}
        </a>
        <button type="button" className="s-burger" aria-label={open ? "Закрыть меню" : "Открыть меню"} aria-expanded={open} onClick={() => setOpen((v) => !v)}>
          <Icon name={open ? "x" : "menu"} />
        </button>
      </div>
    </header>
  );
}

/** Реквизиты продавца услуг (Закон «О защите прав потребителей», ст. 8–9). */
function companyLine(): string {
  const co = site.company;
  if (!co.name) return "Реквизиты исполнителя будут опубликованы здесь до начала работ по договорам.";
  return [co.name, co.inn && `ИНН ${co.inn}`, co.ogrn && `${co.name.startsWith("ИП") ? "ОГРНИП" : "ОГРН"} ${co.ogrn}`, co.address].filter(Boolean).join(" · ");
}

export function SiteFooter() {
  const c = site.contacts;
  const servis = useServisPage();
  return (
    <footer className="s-footer">
      <div className="wrap">
        <div className="foot">
          <div>
            <div className="logo" style={{ marginBottom: 12 }}>
              <Logo />
            </div>
            <p>
              {site.slogan}. Ремонт под ключ с прозрачной сметой и оплатой только за принятые работы.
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
            <Link href="/presentation">Презентация для заказчика</Link>
          </div>
          <div>
            <h4>Услуги</h4>
            {servis && <Link href="/servis">Сервис и тарифы без взаиморасчётов</Link>}
            <Link href="/uslugi/remont-kvartiry-pod-klyuch">Ремонт под ключ</Link>
            <Link href="/uslugi/dizayn-proekt-so-smetoy">Дизайн-проект со сметой</Link>
            <Link href="/uslugi/priemka-remonta">Приёмка ремонта</Link>
            <Link href="/uslugi/tehnadzor-za-remontom">Технадзор</Link>
            <Link href="/uslugi/rabota-dlya-brigad">Работа для бригад</Link>
            <Link href="/blog">Статьи о ремонте</Link>
            <Link href="/en" hrefLang="en">
              English
            </Link>
          </div>
          <div>
            <h4>Кабинет</h4>
            <a href="/login">Войти</a>
            <Link href="/legal/personal-data">Политика персональных данных</Link>
            <Link href="/legal/consent">Согласие на обработку данных</Link>
            <Link href="/legal/terms">Пользовательское соглашение</Link>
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
          {companyLine()}
          <br />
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
