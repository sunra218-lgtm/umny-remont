"use client";

import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "../components";

type Check = { key: string; title: string; ok: boolean; text: string };
type Readiness = { checks: Check[]; ready: boolean; images_month: number; images_platform_month: number };

/** «Готовность к работе»: что подключено по-настоящему, а что пока имитация; свежая ли копия базы. */
export function ReadinessCard() {
  const [data, setData] = useState<Readiness | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Readiness>("/admin/readiness")
      .then(setData)
      .catch((err) => setError(errorText(err)));
  }, []);

  if (error) return <ErrorNote text={error} />;
  if (!data) return null;
  return (
    <section className="card" style={{ marginBottom: 16 }}>
      <h2 style={{ marginTop: 0 }}>Готовность к работе: {data.ready ? "всё подключено" : "есть что подключить"}</h2>
      <div className="table-wrap">
        <table>
          <tbody>
            {data.checks.map((c) => (
              <tr key={c.key}>
                <td style={{ width: 32 }}>{c.ok ? <span className="badge">да</span> : <span className="badge warn">нет</span>}</td>
                <td>
                  <b>{c.title}</b>
                  <div className="muted small">{c.text}</div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
