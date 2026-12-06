"use client";

import { useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote, Loading } from "../components";
import { MiraAvatar } from "../designer-chat";

type Voice = "auto" | "yandex" | "browser" | "off";
type HelperSettings = {
  enabled: boolean;
  use_ai: boolean;
  voice_input: Voice;
  voice_output: Voice;
  yandex_voice: string;
  roles: Record<string, boolean>;
  questions_per_hour: number;
};
type AdminOut = {
  settings: HelperSettings;
  role_titles: Record<string, string>;
  yandex_ready: boolean;
  llm_ready: boolean;
  voice_input_active: "yandex" | "browser" | "off";
  voice_output_active: "yandex" | "browser" | "off";
};

const VOICE_IN: [Voice, string][] = [
  ["auto", "Автоматически: Яндекс SpeechKit (РФ), если есть ключ, иначе браузер"],
  ["yandex", "Яндекс SpeechKit (данные в РФ)"],
  ["browser", "Браузер человека"],
  ["off", "Выключен"],
];
const VOICE_OUT: [Voice, string][] = [
  ["auto", "Автоматически: Яндекс SpeechKit, если есть ключ, иначе голос устройства"],
  ["browser", "Голос устройства (бесплатно)"],
  ["off", "Выключена"],
];
const YANDEX_VOICES = ["alena", "jane", "omazh", "filipp", "ermil", "zahar", "madirus"];
const ACTIVE = { yandex: "Яндекс SpeechKit", browser: "браузер", off: "выключено" };

/** Вкладка «Мира-помощник»: включить, выключить, по ролям, голос. */
export function HelperTab() {
  const [data, setData] = useState<AdminOut | null>(null);
  const [form, setForm] = useState<HelperSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api<AdminOut>("/admin/helper")
      .then((d) => {
        setData(d);
        setForm(d.settings);
      })
      .catch((err) => setError(errorText(err)));
  }, []);

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    setError(null);
    setDone(null);
    try {
      const d = await api<AdminOut>("/admin/helper", { method: "PUT", body: form });
      setData(d);
      setForm(d.settings);
      setDone("Сохранено. Действует сразу: обновите страницу, чтобы увидеть.");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  if (!data || !form) return error ? <ErrorNote text={error} /> : <Loading />;
  const set = <K extends keyof HelperSettings>(k: K, v: HelperSettings[K]) => setForm({ ...form, [k]: v });

  return (
    <form onSubmit={save}>
      <ErrorNote text={error} />
      {done && <p className="devnote">{done}</p>}
      <section className="card">
        <div className="mira-head">
          <MiraAvatar step={form.enabled ? 4 : 1} steps={4} />
          <div style={{ flex: 1 }}>
            <h3 style={{ margin: 0 }}>Мира-помощник на всех страницах</h3>
            <p className="muted small" style={{ margin: 0 }}>
              Кнопка «Спросить Миру» в углу каждой страницы. Подсказывает, куда нажать и как заполнить, текстом и голосом. Видит только названия кнопок и полей на экране.
            </p>
          </div>
        </div>
        <label className="check" style={{ marginTop: 12 }}>
          <input type="checkbox" checked={form.enabled} onChange={(e) => set("enabled", e.target.checked)} /> <b>Мира-помощник включена</b>
        </label>
        <label className="check">
          <input type="checkbox" checked={form.use_ai} onChange={(e) => set("use_ai", e.target.checked)} /> Отвечает нейросеть (модель — во вкладке «Нейросети»)
        </label>
        <p className="muted small">
          {form.use_ai && data.llm_ready
            ? "Нейросеть подключена: Мира отвечает своими словами по описанию страниц."
            : "Без нейросети Мира отвечает готовыми подсказками по странице и частым вопросам."}
        </p>
      </section>

      <section className="card">
        <h3 style={{ marginTop: 0 }}>Для кого включена</h3>
        {Object.entries(data.role_titles).map(([key, title]) => (
          <label key={key} className="check">
            <input type="checkbox" checked={form.roles[key] ?? true} onChange={(e) => set("roles", { ...form.roles, [key]: e.target.checked })} /> {title}
          </label>
        ))}
      </section>

      <section className="card">
        <h3 style={{ marginTop: 0 }}>Голос</h3>
        <label>
          Вопрос голосом (микрофон)
          <select value={form.voice_input} onChange={(e) => set("voice_input", e.target.value as Voice)}>
            {VOICE_IN.map(([v, t]) => (
              <option key={v} value={v}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <p className="muted small">Сейчас: {ACTIVE[data.voice_input_active]}.</p>
        <label>
          Ответ вслух
          <select value={form.voice_output === "yandex" ? "auto" : form.voice_output} onChange={(e) => set("voice_output", e.target.value as Voice)}>
            {VOICE_OUT.map(([v, t]) => (
              <option key={v} value={v}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <p className="muted small">Сейчас: {data.voice_output_active === "browser" ? "голос устройства" : ACTIVE[data.voice_output_active]}.</p>
        <label>
          Голос Яндекса
          <select value={form.yandex_voice} onChange={(e) => set("yandex_voice", e.target.value)}>
            {YANDEX_VOICES.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <p className="muted small">
          {data.yandex_ready
            ? "Ключ Яндекс Облака задан: голос распознаётся и озвучивается в России (152-ФЗ)."
            : "Ключа Яндекс Облака нет: слушает браузер человека, отвечает голос его устройства. Чтобы голос шёл через Яндекс в РФ, нужен ключ YANDEX_API_KEY и YANDEX_FOLDER_ID на сервере."}
        </p>
      </section>

      <section className="card">
        <label>
          Вопросов в час с одного адреса (0 — без ограничения)
          <input type="number" min={0} max={10000} value={form.questions_per_hour} onChange={(e) => set("questions_per_hour", Number(e.target.value) || 0)} />
        </label>
      </section>

      <button type="submit" disabled={saving}>
        {saving ? "Сохраняю…" : "Сохранить"}
      </button>
    </form>
  );
}
