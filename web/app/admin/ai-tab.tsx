"use client";

import { useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";

import { ErrorNote, Loading } from "../components";
import { MiraAvatar } from "../designer-chat";

type AiSettings = {
  llm: "auto" | "yandexgpt" | "gigachat" | "tunnel" | "off";
  image: "auto" | "openai" | "flux" | "yandexart" | "preview";
  yandex_model: string;
  gigachat_model: string;
  openai_model: string;
  openai_quality: "low" | "medium" | "high";
  tunnel_chat_model: string;
  flux_model: string;
  limits_on: boolean;
  images_per_object_month: number;
  images_platform_month: number;
  mira_per_user_day: number;
};

type Provider = { key: string; title: string; kind: "llm" | "image"; abroad: boolean; has_key: boolean; note: string };

type AiOut = {
  settings: AiSettings;
  providers: Provider[];
  llm_active: string | null;
  image_active: string | null;
  openai_base_url: string;
  openai_key_hint: string | null;
  tunnel_from_admin: boolean;
  flux_base_url: string;
  images_month: number;
};

type Check = { ok: boolean; message: string; image_models: string[]; models_total: number; model_found: boolean | null };

const LLM_CHOICES: [AiSettings["llm"], string][] = [
  ["auto", "Автоматически: YandexGPT, если нет — GigaChat, если нет — модель туннеля"],
  ["yandexgpt", "Только YandexGPT"],
  ["gigachat", "Только GigaChat"],
  ["tunnel", "Модель туннеля (SmartAPI и др.)"],
  ["off", "Без нейросети: подсказки по шагам"],
];

const IMAGE_CHOICES: [AiSettings["image"], string][] = [
  ["auto", "Автоматически: OpenAI, если нет — YandexART"],
  ["openai", "OpenAI gpt-image (запасной — YandexART)"],
  ["flux", "Flux (запасной — YandexART)"],
  ["yandexart", "Только YandexART"],
  ["preview", "Без картинок: схема комнаты"],
];

/** Вкладка «Нейросети»: кто отвечает за Миру и кто рисует комнаты, какие версии моделей. */
export function AiTab() {
  const [data, setData] = useState<AiOut | null>(null);
  const [form, setForm] = useState<AiSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [tunnelUrl, setTunnelUrl] = useState("");
  const [tunnelKey, setTunnelKey] = useState("");
  const [check, setCheck] = useState<Check | null>(null);
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    api<AiOut>("/admin/ai")
      .then((d) => {
        setData(d);
        setForm(d.settings);
        setTunnelUrl(d.tunnel_from_admin ? d.openai_base_url : "");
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
      const d = await api<AiOut>("/admin/ai", { method: "PUT", body: form });
      setData(d);
      setForm(d.settings);
      setDone("Сохранено. Действует сразу для всех клиентов.");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  async function saveTunnel(clearKey = false) {
    setError(null);
    setDone(null);
    setCheck(null);
    setSaving(true);
    try {
      const d = await api<AiOut>("/admin/ai/tunnel", {
        method: "PUT",
        body: { base_url: tunnelUrl.trim() || null, key: tunnelKey.trim() || null, clear_key: clearKey },
      });
      setData(d);
      setTunnelKey("");
      setDone(clearKey ? "Ключ туннеля удалён." : "Туннель сохранён. Нажмите «Проверить», чтобы убедиться, что он работает.");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  async function runCheck() {
    setChecking(true);
    setCheck(null);
    try {
      setCheck(await api<Check>("/admin/ai/check", { method: "POST" }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setChecking(false);
    }
  }

  if (!data || !form) return error ? <ErrorNote text={error} /> : <Loading />;
  const title = (key: string | null) => data.providers.find((p) => p.key === key)?.title ?? null;
  const set = <K extends keyof AiSettings>(k: K, v: AiSettings[K]) => setForm({ ...form, [k]: v });

  return (
    <form onSubmit={save}>
      <ErrorNote text={error} />
      {done && <p className="devnote">{done}</p>}
      <div className="ai-grid">
        <section className="card">
          <div className="mira-head">
            <MiraAvatar step={3} steps={5} />
            <div>
              <h3 style={{ margin: 0 }}>Мира — виртуальный дизайнер</h3>
              <p className="muted small" style={{ margin: 0 }}>
                Сейчас отвечает: <b>{title(data.llm_active) ?? "без нейросети, по правилам"}</b>
              </p>
            </div>
          </div>
          <fieldset style={{ border: 0, padding: 0, marginTop: 16 }}>
            <legend className="field-title">Кто отвечает в чате</legend>
            {LLM_CHOICES.map(([key, label]) => (
              <label key={key} className="ai-option">
                <input type="radio" name="llm" checked={form.llm === key} onChange={() => set("llm", key)} />
                {label}
              </label>
            ))}
          </fieldset>
          <label>
            Версия YandexGPT
            <input value={form.yandex_model} onChange={(e) => set("yandex_model", e.target.value)} />
          </label>
          <label>
            Версия GigaChat
            <input value={form.gigachat_model} onChange={(e) => set("gigachat_model", e.target.value)} />
          </label>
          <label>
            Модель туннеля для чата (например gpt-4o-mini)
            <input value={form.tunnel_chat_model} onChange={(e) => set("tunnel_chat_model", e.target.value)} />
          </label>
          <p className="muted small">
            YandexGPT и GigaChat работают в России. В туннель уходит только обезличенный проект: стиль, типы комнат,
            площади и отделка из каталога. Вопросы клиента в любую модель уходят без телефонов, почты и адресов.
          </p>
        </section>

        <section className="card">
          <h3 style={{ marginTop: 0 }}>Картинки комнат</h3>
          <p className="muted small">
            Сейчас рисует: <b>{title(data.image_active) ?? "никто — показываем схему комнаты"}</b>
          </p>
          <fieldset style={{ border: 0, padding: 0 }}>
            <legend className="field-title">Кто рисует</legend>
            {IMAGE_CHOICES.map(([key, label]) => (
              <label key={key} className="ai-option">
                <input type="radio" name="image" checked={form.image === key} onChange={() => set("image", key)} />
                {label}
              </label>
            ))}
          </fieldset>
          <label>
            Версия OpenAI (например gpt-image-2)
            <input value={form.openai_model} onChange={(e) => set("openai_model", e.target.value)} />
          </label>
          <label>
            Качество OpenAI
            <select value={form.openai_quality} onChange={(e) => set("openai_quality", e.target.value as AiSettings["openai_quality"])}>
              <option value="high">Высокое (дороже)</option>
              <option value="medium">Среднее</option>
              <option value="low">Черновое (дешевле)</option>
            </select>
          </label>
          <label>
            Версия Flux
            <input value={form.flux_model} onChange={(e) => set("flux_model", e.target.value)} />
          </label>
          <p className="muted small">
            За границу уходит только описание комнаты: тип, площадь, стиль и отделка из каталога. Адрес, имена, телефоны и фото
            клиента не уходят никогда.
          </p>
        </section>
      </div>

      <section className="card">
        <h3 style={{ marginTop: 0 }}>Потолок расхода</h3>
        <p className="muted small">
          За 30 дней нарисовано картинок: <b>{data.images_month.toLocaleString("ru-RU")}</b> из{" "}
          {data.settings.images_platform_month.toLocaleString("ru-RU")}. Когда лимит исчерпан, клиент видит понятное
          сообщение, а Мира продолжает отвечать по правилам.
        </p>
        <label className="ai-option">
          <input type="checkbox" checked={form.limits_on} onChange={(e) => set("limits_on", e.target.checked)} />
          Ограничивать расход на нейросети
        </label>
        <label>
          Картинок на один объект за 30 дней
          <input
            type="number"
            min={1}
            max={1000}
            value={form.images_per_object_month}
            disabled={!form.limits_on}
            onChange={(e) => set("images_per_object_month", Number(e.target.value) || 1)}
          />
        </label>
        <label>
          Картинок на всю платформу за 30 дней
          <input
            type="number"
            min={1}
            max={1000000}
            value={form.images_platform_month}
            disabled={!form.limits_on}
            onChange={(e) => set("images_platform_month", Number(e.target.value) || 1)}
          />
        </label>
        <label>
          Вопросов Мире от одного человека по объекту за сутки
          <input
            type="number"
            min={1}
            max={10000}
            value={form.mira_per_user_day}
            disabled={!form.limits_on}
            onChange={(e) => set("mira_per_user_day", Number(e.target.value) || 1)}
          />
        </label>
      </section>

      <section className="card">
        <h3 style={{ marginTop: 0 }}>Туннель к OpenAI</h3>
        <p className="muted small">
          Адрес и ключ API-туннеля (например SmartAPI). Ключ хранится зашифрованным, после сохранения виден только его конец.
        </p>
        <label>
          Адрес API (base URL)
          <input
            value={tunnelUrl}
            onChange={(e) => setTunnelUrl(e.target.value)}
            placeholder="https://…/v1"
            inputMode="url"
            autoComplete="off"
          />
        </label>
        <label>
          Ключ {data.openai_key_hint && <span className="muted small">(сейчас: {data.openai_key_hint})</span>}
          <input
            type="password"
            value={tunnelKey}
            onChange={(e) => setTunnelKey(e.target.value)}
            placeholder={data.openai_key_hint ? "Оставьте пустым, чтобы не менять" : "sk-…"}
            autoComplete="off"
          />
        </label>
        <p className="actions">
          <button type="button" className="primary" disabled={saving} onClick={() => void saveTunnel()}>
            Сохранить туннель
          </button>{" "}
          <button type="button" className="secondary" disabled={checking || !data.openai_key_hint} onClick={() => void runCheck()}>
            {checking ? "Проверяем…" : "Проверить"}
          </button>{" "}
          {data.openai_key_hint && (
            <button type="button" className="link" disabled={saving} onClick={() => void saveTunnel(true)}>
              Удалить ключ
            </button>
          )}
        </p>
        {check && (
          <p className={check.ok && check.model_found ? "devnote" : "note-warn"}>
            {check.message}
            {check.ok && check.models_total > 0 && <span className="muted small"> Всего моделей у туннеля: {check.models_total}.</span>}
          </p>
        )}
      </section>

      <section className="card">
        <h3 style={{ marginTop: 0 }}>Подключение</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Сервис</th>
                <th>Где</th>
                <th>Ключ на сервере</th>
              </tr>
            </thead>
            <tbody>
              {data.providers.map((p) => (
                <tr key={p.key}>
                  <td>
                    {p.title}
                    <div className="muted small">{p.note}</div>
                  </td>
                  <td>{p.abroad ? "За рубежом" : "Россия"}</td>
                  <td>{p.has_key ? <span className="badge">есть</span> : <span className="badge warn">нет</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted small">
          Ключ туннеля OpenAI вводится выше, остальные ключи — в настройках сервера (файл .env). Сейчас OpenAI идёт через:{" "}
          {data.openai_base_url}. Адрес Flux: {data.flux_base_url}.
        </p>
      </section>
      <button type="submit" className="primary" disabled={saving}>
        {saving ? "Сохраняем…" : "Сохранить"}
      </button>
    </form>
  );
}
