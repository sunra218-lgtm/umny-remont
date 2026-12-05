"use client";

import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote } from "../components";

/** Переключатель «Приём заявок»: выключенный закрывает формы сайта и регистрацию новых телефонов. */
export function IntakeSwitch() {
  const [open, setOpen] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<{ intake_open: boolean }>("/site/settings")
      .then((d) => setOpen(d.intake_open))
      .catch((err) => setError(errorText(err)));
  }, []);

  async function toggle() {
    if (open === null) return;
    setBusy(true);
    setError(null);
    try {
      const d = await api<{ intake_open: boolean }>("/admin/site/intake", { method: "PUT", body: { open: !open } });
      setOpen(d.intake_open);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <h2 style={{ marginTop: 0 }}>Приём заявок: {open === null ? "…" : open ? "включён" : "выключен"}</h2>
      <p className="muted">
        {open === false
          ? "Формы на сайте показывают «Скоро запуск» и ничего не сохраняют, новые телефоны не могут зарегистрироваться. Уже зарегистрированные входят как обычно, страницы сайта открыты."
          : "Сайт принимает заявки, новые люди могут зарегистрироваться в кабинете. Выключите, если нужно временно перестать собирать данные."}
      </p>
      <button type="button" className="secondary" disabled={busy || open === null} onClick={() => void toggle()}>
        {busy ? "Сохраняем…" : open ? "Выключить приём заявок" : "Включить приём заявок"}
      </button>
      <ErrorNote text={error} />
    </div>
  );
}
