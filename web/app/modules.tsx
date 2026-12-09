"use client";

// Модули объекта: какую часть работы ведёт сервис, а какую — специалист, который привёл клиента.
// Сервер: backend/app/domain/modules.py, /objects/{id}/modules.

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";
import { t, useLang, type Key } from "@/lib/i18n";
import type { ModuleCode, ModulePreset, RepairObject } from "@/lib/types";

import { ErrorNote } from "./components";

export const MODULES: ModuleCode[] = ["design", "materials", "nadzor", "inspector", "movein"];
export const PRESETS: Exclude<ModulePreset, "custom">[] = ["customer", "designer", "builder", "realtor"];
const PRESET_MODULES: Record<Exclude<ModulePreset, "custom">, ModuleCode[]> = {
  customer: MODULES,
  designer: ["materials", "nadzor", "inspector"],
  builder: [],
  realtor: MODULES,
};
const TURNKEY_REQUIRED: ModuleCode[] = ["nadzor", "inspector"];

export function moduleOn(obj: RepairObject, m: ModuleCode): boolean {
  return !obj.modules || obj.modules.includes(m);
}

export function offModules(obj: RepairObject): ModuleCode[] {
  return MODULES.filter((m) => !moduleOn(obj, m));
}

type ModulesState = {
  preset: ModulePreset;
  modules: ModuleCode[];
  items: { code: ModuleCode; on: boolean; locked: boolean }[];
  editable: boolean;
  locked_reason: string | null;
  own_design_url: string | null;
  own_design_note: string | null;
  can_edit_own_design: boolean;
  suggested_preset: ModulePreset | null;
};

function withRequired(mods: ModuleCode[], workModel: string | undefined): ModuleCode[] {
  const set = new Set(mods);
  if (workModel !== "nadzor") TURNKEY_REQUIRED.forEach((m) => set.add(m));
  return MODULES.filter((m) => set.has(m));
}

/** Выбор «кто привёл клиента» при добавлении квартиры. */
export function PresetPicker({ value, onChange }: { value: ModulePreset; onChange: (v: Exclude<ModulePreset, "custom">) => void }) {
  const [lang] = useLang();
  return (
    <div style={{ gridColumn: "1 / -1" }}>
      <label htmlFor="preset">{t(lang, "mod.who")}</label>
      <select id="preset" value={value} onChange={(e) => onChange(e.target.value as Exclude<ModulePreset, "custom">)}>
        {PRESETS.map((p) => (
          <option key={p} value={p}>
            {t(lang, `mod.preset.${p}` as Key)}
          </option>
        ))}
      </select>
      <p className="muted small" style={{ marginTop: 4 }}>
        {t(lang, `mod.preset.${value === "custom" ? "customer" : value}.text` as Key)}
      </p>
    </div>
  );
}

export function PresetBadge({ obj }: { obj: RepairObject }) {
  const [lang] = useLang();
  const p = obj.modules_preset;
  if (p !== "designer" && p !== "builder" && p !== "realtor") return null;
  return <span className="badge">{t(lang, `mod.badge.${p}` as Key)}</span>;
}

/** Блок на странице объекта: набор по роли и переключатели модулей. */
export function ModulesSection({ obj, onChanged }: { obj: RepairObject; onChanged: () => Promise<void> }) {
  const [lang] = useLang();
  const [state, setState] = useState<ModulesState | null>(null);
  const [draft, setDraft] = useState<ModuleCode[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const s = await api<ModulesState>(`/objects/${obj.id}/modules`);
      setState(s);
      setDraft(s.modules);
    } catch (err) {
      setError(errorText(err));
    }
  }, [obj.id]);
  useEffect(() => {
    void load();
  }, [load, obj.work_model]);

  if (!state) return error ? <section className="card"><ErrorNote text={error} /></section> : null;

  async function save(body: { preset?: string; modules?: ModuleCode[] }) {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const s = await api<ModulesState>(`/objects/${obj.id}/modules`, { method: "PUT", body });
      setState(s);
      setDraft(s.modules);
      setSaved(true);
      await onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const changed = draft.join() !== state.modules.join();
  const lockedOf = (m: ModuleCode) => state.items.find((i) => i.code === m)?.locked ?? false;
  return (
    <section className="card">
      <h2>{t(lang, "mod.title")}</h2>
      <p className="muted small">{t(lang, "mod.lead")}</p>
      {state.suggested_preset && state.suggested_preset !== state.preset && state.editable && (
        <p className="small">
          {t(lang, "mod.suggest", { name: t(lang, `mod.preset.${state.suggested_preset}` as Key) })}{" "}
          <button className="link" disabled={busy} onClick={() => void save({ preset: state.suggested_preset! })}>
            {t(lang, "mod.save")}
          </button>
        </p>
      )}
      {state.editable ? (
        <div>
          <label htmlFor="mod-preset">{t(lang, "mod.who")}</label>
          <select id="mod-preset" value={state.preset} disabled={busy} onChange={(e) => void save({ preset: e.target.value })}>
            {PRESETS.map((p) => (
              <option key={p} value={p}>
                {t(lang, `mod.preset.${p}` as Key)}
              </option>
            ))}
            {state.preset === "custom" && <option value="custom">{t(lang, "mod.preset.custom")}</option>}
          </select>
        </div>
      ) : (
        <p>
          <b>{t(lang, `mod.preset.${state.preset}` as Key)}</b>
        </p>
      )}
      <div style={{ marginTop: 12 }}>
        {MODULES.map((m) => {
          const on = draft.includes(m);
          const locked = lockedOf(m);
          return (
            <div key={m} style={{ marginBottom: 8 }}>
              <label className="check">
                <input
                  type="checkbox"
                  checked={on}
                  disabled={!state.editable || locked || busy}
                  onChange={(e) => setDraft(withRequired(e.target.checked ? [...draft, m] : draft.filter((x) => x !== m), obj.work_model))}
                />
                <span>
                  <b>{t(lang, `mod.${m}` as Key)}</b> — {on ? t(lang, "mod.on") : t(lang, "mod.off")}
                  <span className="muted small" style={{ display: "block" }}>
                    {t(lang, `mod.${m}.text` as Key)}
                    {locked && <> {t(lang, "mod.locked")}</>}
                  </span>
                </span>
              </label>
            </div>
          );
        })}
      </div>
      <p className="muted small">{t(lang, "mod.base")}</p>
      {state.locked_reason === "plan-paid" && <p className="small">{t(lang, "mod.paid")}</p>}
      {state.editable && (
        <div className="row">
          <button className="primary small" disabled={!changed || busy} onClick={() => void save({ modules: draft })}>
            {t(lang, "mod.save")}
          </button>
          {saved && !changed && <span className="ok">{t(lang, "mod.saved")}</span>}
        </div>
      )}
      <ErrorNote text={error} />
    </section>
  );
}

/** Вместо дизайн-проекта сервиса — ссылка на проект своего дизайнера. */
export function OwnDesign({ obj }: { obj: RepairObject }) {
  const [lang] = useLang();
  const [state, setState] = useState<ModulesState | null>(null);
  const [url, setUrl] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    void api<ModulesState>(`/objects/${obj.id}/modules`).then(
      (s) => {
        setState(s);
        setUrl(s.own_design_url ?? "");
        setNote(s.own_design_note ?? "");
      },
      (err) => setError(errorText(err)),
    );
  }, [obj.id]);

  async function save(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSaved(false);
    try {
      const s = await api<ModulesState>(`/objects/${obj.id}/own-design`, { method: "PUT", body: { url, note } });
      setState(s);
      setSaved(true);
    } catch (err) {
      setError(errorText(err));
    }
  }

  if (!state) return error ? <section className="card"><ErrorNote text={error} /></section> : null;
  return (
    <section className="card">
      <h2>{t(lang, "mod.own.title")}</h2>
      <p className="muted small">{t(lang, "mod.own.lead")}</p>
      {state.own_design_url ? (
        <p>
          <a href={state.own_design_url} target="_blank" rel="noopener noreferrer nofollow">
            {t(lang, "mod.own.open")}
          </a>
          {state.own_design_note && <span className="muted"> · {state.own_design_note}</span>}
        </p>
      ) : (
        <p className="muted">{t(lang, "mod.own.none")}</p>
      )}
      {state.can_edit_own_design && (
        <form onSubmit={save} className="grid2">
          <div>
            <label htmlFor="own-url">{t(lang, "mod.own.url")}</label>
            <input id="own-url" type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" />
          </div>
          <div>
            <label htmlFor="own-note">{t(lang, "mod.own.note")}</label>
            <input id="own-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} />
          </div>
          <div className="row" style={{ gridColumn: "1 / -1" }}>
            <button type="submit" className="secondary small">
              {t(lang, "mod.save")}
            </button>
            {saved && <span className="ok">{t(lang, "mod.saved")}</span>}
          </div>
        </form>
      )}
      <ErrorNote text={error} />
    </section>
  );
}

