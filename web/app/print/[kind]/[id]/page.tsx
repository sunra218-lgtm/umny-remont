"use client";

// Печать и PDF договора подряда и акта этапа: один и тот же текст видят заказчик и строитель.
// «Сохранить как PDF» — через окно печати браузера, файл можно переслать второй стороне.

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote, Loading } from "../../../components";

type Contract = { ready: boolean; waiting_for: string | null; text: string | null; signed_at: string | null; contractor_signed_at: string | null };
type Doc = { title: string; text: string };

const when = (iso: string | null) =>
  iso ? `подписан кодом из СМС ${new Date(iso).toLocaleString("ru-RU", { timeZone: "Europe/Moscow" })} (МСК)` : "не подписан";

export default function PrintPage() {
  const { kind, id } = useParams<{ kind: string; id: string }>();
  const [doc, setDoc] = useState<Doc | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        if (kind === "act") {
          setDoc(await api<Doc>(`/acts/${id}/document`));
        } else if (kind === "contract") {
          const c = await api<Contract>(`/objects/${id}/contract`);
          if (!c.ready || !c.text) throw new Error(c.waiting_for ?? "Договор ещё не готов");
          setDoc({
            title: "Договор подряда",
            text: `${c.text}\nПодписи\nЗаказчик: ${when(c.signed_at)}\nПодрядчик: ${when(c.contractor_signed_at)}\n`,
          });
        } else {
          throw new Error("Документ не найден");
        }
      } catch (err) {
        setError(err instanceof Error && !("status" in err) ? err.message : errorText(err));
      }
    })();
  }, [kind, id]);

  useEffect(() => {
    if (doc) document.title = doc.title;
  }, [doc]);

  if (error) return <main className="wrap"><ErrorNote text={error} /></main>;
  if (!doc) return <main className="wrap"><Loading /></main>;
  return (
    <main className="wrap print-doc">
      <div className="row no-print" style={{ margin: "16px 0" }}>
        <button className="primary" onClick={() => window.print()}>
          Распечатать или сохранить PDF
        </button>
        <button className="secondary" onClick={() => history.back()}>
          Назад
        </button>
      </div>
      <pre className="contract-text">{doc.text}</pre>
    </main>
  );
}
