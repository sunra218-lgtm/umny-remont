"use client";

import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { money, t, useLang, type Key } from "@/lib/i18n";

import { ErrorNote, Loading, Shell } from "../../../components";
import { LangSwitch, type Charge } from "../../../nadzor";

function backUrl(c: Charge): string {
  if (c.kind === "test") return "/admin";
  if (c.kind === "design" && c.object_id) return `/objects/${c.object_id}/design`;
  if (c.kind === "visits" && c.object_id) return `/objects/${c.object_id}#services`;
  if (c.kind === "supervision" && c.object_id) return `/objects/${c.object_id}#supervision`;
  return "/cabinet#crm";
}

/**
 * Оплата услуги платформы (тариф, выезды, пакет дизайна, подписка CRM). Сюда человек
 * возвращается из Т-Банка (?result=success|fail): если уведомление банка ещё не пришло,
 * страница сама спрашивает статус оплаты. Без параметра — тестовая страница имитации банка
 * или ссылка на оплату в Т-Банке.
 */
export default function ChargePayPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const result = useSearchParams().get("result");
  const { me, loading } = useRequireAuth();
  const [lang, setLang] = useLang();
  const [charge, setCharge] = useState<Charge | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (me) api<Charge>(`/charges/${id}`).then(setCharge).catch((err) => setError(errorText(err)));
  }, [me, id]);

  const waiting = result !== null && charge?.status === "pending";
  const gateway = charge?.gateway;
  useEffect(() => {
    if (!waiting) return;
    let tries = 0;
    const timer = setInterval(() => {
      tries += 1;
      if (tries > 40) return clearInterval(timer);
      // Счёт Т-Банка: спрашиваем статус у банка (на случай, если уведомление не дошло).
      const ask =
        gateway === "tbank"
          ? api<Charge>(`/charges/${id}/check`, { method: "POST" })
          : api<Charge>(`/charges/${id}`);
      ask
        .then((c) => {
          if (c.status !== "pending") {
            clearInterval(timer);
            router.replace(backUrl(c));
          }
        })
        .catch(() => undefined);
    }, 3000);
    return () => clearInterval(timer);
  }, [waiting, id, router, gateway]);

  async function pay(success: boolean) {
    setBusy(true);
    setError(null);
    try {
      const c = await api<Charge>(`/fake-bank/charges/${id}/pay`, { method: "POST", body: { success } });
      router.replace(backUrl(c));
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  if (loading || !me) return <Shell><Loading /></Shell>;
  return (
    <Shell>
      <div className="row between">
        <h1>{t(lang, "pay.title")}</h1>
        <LangSwitch lang={lang} setLang={setLang} />
      </div>
      {result === null && charge?.gateway !== "tbank" && <p className="devnote">{t(lang, "pay.test")}</p>}
      {charge?.test_mode && <p className="devnote">{t(lang, "pay.tbank_test")}</p>}
      {!charge ? (
        error ? <ErrorNote text={error} /> : <Loading />
      ) : (
        <section className="card">
          <h2>{charge.purpose}</h2>
          <p>
            <b>{money(charge.amount_minor, charge.currency, lang)}</b>
          </p>
          {waiting ? (
            <p>
              {result === "fail" ? t(lang, "pay.fail") : t(lang, "pay.wait")} <a href={backUrl(charge)}>{t(lang, "pay.back")}</a>
            </p>
          ) : charge.status === "pending" && charge.gateway === "tbank" ? (
            charge.pay_url && (
              <a className="button primary" href={charge.pay_url}>
                {t(lang, "pay.go")}
              </a>
            )
          ) : charge.status === "pending" ? (
            <div className="row">
              <button className="primary" disabled={busy} onClick={() => void pay(true)}>
                {t(lang, "pay.do", { amount: money(charge.amount_minor, charge.currency, lang) })}
              </button>
              <button className="secondary" disabled={busy} onClick={() => void pay(false)}>
                {t(lang, "pay.cancel")}
              </button>
            </div>
          ) : (
            <p>
              {t(lang, `pay.status.${charge.status}` as Key)}. <a href={backUrl(charge)}>{t(lang, "pay.back")}</a>
            </p>
          )}
          <ErrorNote text={error} />
        </section>
      )}
    </Shell>
  );
}
