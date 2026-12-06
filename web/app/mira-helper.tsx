"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";

import { isPriceQuestion, priceAnswer } from "./(site)/_ui/assistant";
import { MiraAvatar } from "./designer-chat";

/**
 * Мира-помощник: всегда рядом, на любой странице и для любой роли. Подсказывает текстом и
 * голосом, куда нажать и как заполнить. Видит только названия кнопок, полей и заголовков на
 * экране (не то, что в них вписано), и называет кнопки так, как они подписаны, — их можно
 * подсветить кнопкой «Показать».
 *
 * Включается и выключается в админке («Мира-помощник»): целиком, по ролям, голос отдельно.
 * Сам человек может свернуть Миру в значок и выключить озвучку.
 */

type Config = {
  enabled: boolean;
  role: string;
  greeting: string;
  ai: boolean;
  voice_input: "yandex" | "browser" | "off";
  voice_output: "yandex" | "browser" | "off";
};
type Msg = { role: "user" | "assistant"; text: string; points?: string[] };
type PageCtx = { path: string; title: string; headings: string[]; buttons: string[]; fields: string[] };

const HIDE_ON = /^\/(print|presentation)(\/|$)/;
const STORE = "mira-helper:history";
const PREFS = "mira-helper:prefs";

const QUICK: Record<string, string[]> = {
  guest: ["Что вы делаете?", "Сколько стоит ремонт?", "Как начать?"],
  customer: ["Что мне сделать дальше?", "Что на этой странице?", "Как заполнить?"],
  builder: ["Что сделать сейчас?", "Как сдать этап?", "Как отправить смету?"],
  designer: ["Как взять проект?", "Как заполнить профиль?", "Что на этой странице?"],
  partner: ["Где моя ссылка?", "Как получить выплату?", "Что на этой странице?"],
  inspector: ["Как принять этап?", "Где мои выезды?", "Что на этой странице?"],
  admin: ["Что на этой странице?", "Как подключить бригаду?", "Как выключить Миру?"],
};
const QUICK_EN = ["What is on this page?", "What should I do next?", "How do I fill this in?"];

function isEn(path: string): boolean {
  return path === "/en" || path.startsWith("/en/");
}

// ---------- что видно на странице ----------

function visible(el: Element): boolean {
  const h = el as HTMLElement;
  if (h.closest("[data-mira-helper], [data-private], [hidden], [aria-hidden='true']")) return false;
  const r = h.getBoundingClientRect();
  return r.width > 0 && r.height > 0 && getComputedStyle(h).visibility !== "hidden";
}

function label(el: Element): string {
  const h = el as HTMLElement;
  const text = (h.getAttribute("aria-label") || h.innerText || h.textContent || "").replace(/\s+/g, " ").trim();
  return text.length > 1 && text.length <= 70 ? text : "";
}

function fieldLabel(el: Element): string {
  const input = el as HTMLInputElement;
  if (input.type === "hidden" || input.type === "password") return "";
  const byFor = input.id ? document.querySelector(`label[for="${CSS.escape(input.id)}"]`) : null;
  const wrap = input.closest("label");
  const raw = (byFor?.textContent || wrap?.childNodes[0]?.textContent || input.getAttribute("aria-label") || input.placeholder || "").replace(/\s+/g, " ").trim();
  return raw.length > 1 && raw.length <= 70 ? raw : "";
}

function uniq(items: string[], max: number): string[] {
  return [...new Set(items.filter(Boolean))].slice(0, max);
}

/** Только подписи элементов. Значения полей, текст абзацев и списков не собираем. */
function scanPage(path: string): PageCtx {
  const all = (sel: string) => [...document.querySelectorAll(sel)].filter(visible);
  return {
    path,
    title: document.title,
    headings: uniq(all("h1, h2, h3, legend").map(label), 30),
    buttons: uniq(all("button, a[href], [role='button'], [role='tab'], summary").map(label), 60),
    fields: uniq(all("input, select, textarea").map(fieldLabel), 40),
  };
}

/** Прокрутить к кнопке или полю и подсветить. */
function spotlight(text: string): boolean {
  const want = text.toLowerCase();
  const els = [...document.querySelectorAll("button, a[href], [role='button'], [role='tab'], summary, label, input, select, textarea")].filter(visible);
  const el =
    els.find((e) => label(e).toLowerCase() === want) ??
    els.find((e) => ["INPUT", "SELECT", "TEXTAREA"].includes(e.tagName) && fieldLabel(e).toLowerCase() === want) ??
    els.find((e) => label(e).toLowerCase().includes(want));
  if (!el) return false;
  const target = el.tagName === "LABEL" ? (el as HTMLLabelElement).control ?? el : el;
  target.scrollIntoView({ behavior: "smooth", block: "center" });
  target.classList.add("mira-spot");
  setTimeout(() => target.classList.remove("mira-spot"), 2600);
  if (["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName)) (target as HTMLElement).focus({ preventScroll: true });
  return true;
}

// ---------- голос ----------

type Recognizer = { start(): void; stop(): void; abort(): void; lang: string; interimResults: boolean; onresult: ((e: { results: { 0: { transcript: string } }[] }) => void) | null; onend: (() => void) | null; onerror: (() => void) | null };

function browserRecognizer(): (new () => Recognizer) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null) as (new () => Recognizer) | null;
}

/** Запись для SpeechKit: LPCM 16 бит, 16 кГц, моно, не дольше 25 секунд. */
class PcmRecorder {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: ScriptProcessorNode | null = null;
  private chunks: Float32Array[] = [];
  private rate = 48000;

  async start(onLimit: () => void): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    this.ctx = new AudioContext();
    this.rate = this.ctx.sampleRate;
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.node = this.ctx.createScriptProcessor(4096, 1, 1);
    this.chunks = [];
    let total = 0;
    this.node.onaudioprocess = (e) => {
      const data = new Float32Array(e.inputBuffer.getChannelData(0));
      this.chunks.push(data);
      total += data.length;
      if (total > this.rate * 25) onLimit();
    };
    src.connect(this.node);
    this.node.connect(this.ctx.destination);
  }

  async stop(): Promise<Blob> {
    this.node?.disconnect();
    this.stream?.getTracks().forEach((t) => t.stop());
    await this.ctx?.close();
    const ratio = this.rate / 16000;
    const len = this.chunks.reduce((n, c) => n + c.length, 0);
    const all = new Float32Array(len);
    let o = 0;
    for (const c of this.chunks) {
      all.set(c, o);
      o += c.length;
    }
    const out = new Int16Array(Math.floor(len / ratio));
    for (let i = 0; i < out.length; i++) {
      const s = Math.max(-1, Math.min(1, all[Math.floor(i * ratio)]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return new Blob([out.buffer], { type: "application/octet-stream" });
  }
}

let currentAudio: HTMLAudioElement | null = null;

function stopSpeaking() {
  currentAudio?.pause();
  currentAudio = null;
  if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
}

function speakInBrowser(text: string, en: boolean) {
  if (!("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = en ? "en-US" : "ru-RU";
  const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith(en ? "en" : "ru"));
  // Голос самого устройства: текст не уходит в чужие сервисы.
  u.voice = voices.find((v) => v.localService) ?? voices[0] ?? null;
  u.rate = 1.02;
  window.speechSynthesis.speak(u);
}

async function speak(text: string, mode: Config["voice_output"], en: boolean) {
  stopSpeaking();
  if (mode === "off") return;
  if (mode === "yandex" && !en) {
    try {
      const resp = await fetch("/api/v1/helper/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ text }),
      });
      if (resp.ok) {
        const url = URL.createObjectURL(await resp.blob());
        currentAudio = new Audio(url);
        currentAudio.onended = () => URL.revokeObjectURL(url);
        await currentAudio.play();
        return;
      }
    } catch {
      /* озвучит браузер */
    }
  }
  speakInBrowser(text, en);
}

// ---------- окно ----------

type Prefs = { mini: boolean; voice: boolean };

function loadPrefs(): Prefs {
  try {
    return { mini: false, voice: false, ...(JSON.parse(localStorage.getItem(PREFS) ?? "{}") as Partial<Prefs>) };
  } catch {
    return { mini: false, voice: false };
  }
}

export function MiraHelper() {
  const pathname = usePathname() ?? "/";
  const { me } = useAuth();
  const [cfg, setCfg] = useState<Config | null>(null);
  const [open, setOpen] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [prefs, setPrefs] = useState<Prefs>({ mini: false, voice: false });
  const box = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const recorder = useRef<PcmRecorder | null>(null);
  const recognizer = useRef<Recognizer | null>(null);
  const hidden = HIDE_ON.test(pathname);
  const en = isEn(pathname);
  const lite = /^\/(lite|l\/)/.test(pathname);

  useEffect(() => {
    setPrefs(loadPrefs());
    try {
      setMsgs((JSON.parse(sessionStorage.getItem(STORE) ?? "[]") as Msg[]).slice(-30));
    } catch {
      /* пусто */
    }
  }, []);

  useEffect(() => {
    try {
      sessionStorage.setItem(STORE, JSON.stringify(msgs.slice(-30)));
    } catch {
      /* ничего */
    }
  }, [msgs]);

  const savePrefs = (p: Partial<Prefs>) =>
    setPrefs((old) => {
      const next = { ...old, ...p };
      try {
        localStorage.setItem(PREFS, JSON.stringify(next));
      } catch {
        /* ничего */
      }
      return next;
    });

  // Роль зависит от страницы (админ на «Администрировании», бригада в приложении бригады).
  useEffect(() => {
    if (hidden) return;
    const q = new URLSearchParams({ path: pathname });
    if (lite) q.set("role_hint", "builder");
    api<Config>(`/helper/config?${q}`)
      .then(setCfg)
      .catch(() => setCfg(null));
  }, [pathname, me?.id, hidden, lite]);

  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight, behavior: "smooth" });
  }, [msgs, open, busy]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: globalThis.KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  useEffect(() => () => stopSpeaking(), []);

  const ask = useCallback(
    async (q: string, byVoice = false) => {
      const question = q.trim();
      if (!question || busy || !cfg) return;
      const before = msgs;
      const next: Msg[] = [...msgs, { role: "user", text: question }];
      setMsgs(next);
      setText("");
      setError(null);
      // Гостю сайта цену считаем тут же, по калькулятору сайта.
      if (cfg.role === "guest" && !en && isPriceQuestion(question)) {
        const reply = priceAnswer(question);
        setMsgs([...next, { role: "assistant", text: reply }]);
        if (byVoice || prefs.voice) void speak(reply, cfg.voice_output, en);
        return;
      }
      setBusy(true);
      try {
        const res = await api<{ reply: string; points: string[] }>("/helper/ask", {
          method: "POST",
          body: {
            text: question,
            page: scanPage(pathname),
            history: before.slice(-8).map((m) => ({ role: m.role, text: m.text })),
            role_hint: lite ? "builder" : null,
          },
        });
        setMsgs([...next, { role: "assistant", text: res.reply, points: res.points }]);
        if (byVoice || prefs.voice) void speak(res.reply, cfg.voice_output, en);
      } catch (err) {
        setError(errorText(err));
        setMsgs(before);
        setText(question);
      } finally {
        setBusy(false);
      }
    },
    [busy, cfg, msgs, pathname, lite, prefs.voice, en],
  );

  async function finishRecording() {
    const rec = recorder.current;
    if (!rec) return;
    recorder.current = null;
    setListening(false);
    setBusy(true);
    try {
      const audio = await rec.stop();
      const resp = await fetch("/api/v1/helper/stt?rate=16000", {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream", "Idempotency-Key": crypto.randomUUID() },
        body: audio,
      });
      const data = (await resp.json()) as { text?: string; title?: string };
      setBusy(false);
      if (!resp.ok || !data.text) {
        setError(resp.ok ? "Не расслышала. Скажите ещё раз или напишите." : `${data.title ?? "Ошибка"}. Напишите вопрос текстом.`);
        return;
      }
      await ask(data.text, true);
    } catch {
      setBusy(false);
      setError("Не получилось записать. Напишите вопрос текстом.");
    }
  }

  async function listen() {
    if (!cfg || busy) return;
    stopSpeaking();
    setError(null);
    if (listening) {
      if (recorder.current) await finishRecording();
      else recognizer.current?.stop();
      return;
    }
    if (cfg.voice_input === "yandex" && !en && typeof navigator.mediaDevices?.getUserMedia === "function") {
      const rec = new PcmRecorder();
      try {
        await rec.start(() => void finishRecording());
        recorder.current = rec;
        setListening(true);
      } catch {
        setError("Разрешите доступ к микрофону в настройках браузера.");
      }
      return;
    }
    const R = browserRecognizer();
    if (!R) {
      setError(en ? "Voice input is not supported in this browser." : "Этот браузер не умеет слушать. Напишите вопрос текстом.");
      return;
    }
    const r = new R();
    r.lang = en ? "en-US" : "ru-RU";
    r.interimResults = false;
    let heard = "";
    r.onresult = (e) => {
      heard = e.results[0]?.[0]?.transcript ?? "";
    };
    r.onerror = () => setError(en ? "Could not hear you." : "Не расслышала. Скажите ещё раз или напишите.");
    r.onend = () => {
      setListening(false);
      recognizer.current = null;
      if (heard.trim()) void ask(heard, true);
    };
    recognizer.current = r;
    setListening(true);
    r.start();
  }

  function send(e: FormEvent) {
    e.preventDefault();
    void ask(text);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && window.matchMedia("(pointer: fine)").matches) {
      e.preventDefault();
      void ask(text);
    }
  }

  if (hidden || !cfg?.enabled) return null;
  const hasLeadForm = open && typeof document !== "undefined" && document.getElementById("zayavka") !== null;
  const canListen = cfg.voice_input !== "off" && (cfg.voice_input === "yandex" || browserRecognizer() !== null);
  const canSpeak = cfg.voice_output !== "off";
  const quick = en ? QUICK_EN : QUICK[cfg.role] ?? QUICK.customer;
  const t = en
    ? { name: "Mira · assistant", ask: "Ask", ph: "Your question", show: "Show", clear: "Clear", mini: "Collapse to icon", close: "Close", think: "Mira is thinking…", listen: "Speak", stop: "Stop", voiceOn: "Read answers aloud", play: "Listen", note: "Mira sees only button and field names on this page, not what you type in them. Do not send phone numbers or addresses." }
    : { name: "Мира · помощник", ask: "Спросить", ph: "Ваш вопрос", show: "Показать", clear: "Очистить", mini: "Свернуть в значок", close: "Закрыть", think: "Мира думает…", listen: "Сказать голосом", stop: "Стоп, отправить", voiceOn: "Читать ответы вслух", play: "Прослушать", note: "Мира видит только названия кнопок и полей на странице, а не то, что вы в них вписали. Не пишите сюда телефон и адрес." };

  return (
    <div data-mira-helper className="mira-helper">
      {open && (
        <section className="mira-helper-panel" role="dialog" aria-label={t.name}>
          <header>
            <MiraAvatar step={2} steps={4} size={30} />
            <b>{t.name}</b>
            {canSpeak && (
              <button
                type="button"
                className={`mh-icon${prefs.voice ? " on" : ""}`}
                aria-pressed={prefs.voice}
                title={t.voiceOn}
                aria-label={t.voiceOn}
                onClick={() => {
                  if (prefs.voice) stopSpeaking();
                  savePrefs({ voice: !prefs.voice });
                }}
              >
                <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                  <path d="M4 9v6h4l5 4V5L8 9H4z" />
                  {prefs.voice ? <path d="M16 8.5a5 5 0 0 1 0 7M19 6a9 9 0 0 1 0 12" /> : <path d="M17 9l5 6M22 9l-5 6" />}
                </svg>
              </button>
            )}
            <button type="button" className="mh-icon" title={t.close} aria-label={t.close} onClick={() => setOpen(false)}>
              <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          </header>
          <div className="mh-msgs" ref={box} aria-live="polite">
            <div className="mh-msg">{en ? "Hello! I am Mira, the Moonra assistant. Ask me what is unclear on this page: where to click, how to fill in, what to do next." : cfg.greeting}</div>
            {msgs.map((m, i) => (
              <div key={i} className={m.role === "user" ? "mh-msg me" : "mh-msg"}>
                {m.text}
                {m.role === "assistant" && (
                  <div className="mh-actions">
                    {m.points?.map((p) => (
                      <button key={p} type="button" className="mh-chip" onClick={() => spotlight(p) && window.matchMedia("(max-width: 640px)").matches && setOpen(false)}>
                        {t.show} «{p}»
                      </button>
                    ))}
                    {canSpeak && (
                      <button type="button" className="mh-chip" onClick={() => void speak(m.text, cfg.voice_output, en)}>
                        ▶ {t.play}
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
            {busy && <div className="mh-msg muted">{t.think}</div>}
          </div>
          {error && (
            <p className="mh-error" role="alert">
              {error}
            </p>
          )}
          <div className="mh-quick">
            {cfg.role === "guest" && hasLeadForm && (
              <button
                type="button"
                className="mh-chip strong"
                onClick={() => {
                  setOpen(false);
                  document.getElementById("zayavka")?.scrollIntoView({ behavior: "smooth" });
                }}
              >
                {en ? "Leave a phone number" : "Оставить телефон"}
              </button>
            )}
            {quick.map((q) => (
              <button key={q} type="button" className="mh-chip" disabled={busy} onClick={() => void ask(q)}>
                {q}
              </button>
            ))}
          </div>
          <form onSubmit={send} className="mh-form">
            <label className="sr-only" htmlFor="mira-helper-q">
              {t.ph}
            </label>
            <textarea
              id="mira-helper-q"
              ref={field}
              rows={2}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={listening ? (en ? "Listening…" : "Слушаю…") : t.ph}
              maxLength={1000}
              disabled={busy || listening}
            />
            {canListen && (
              <button
                type="button"
                className={`mh-mic${listening ? " on" : ""}`}
                onClick={() => void listen()}
                disabled={busy}
                aria-label={listening ? t.stop : t.listen}
                title={listening ? t.stop : t.listen}
              >
                <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                  {listening ? <rect x="7" y="7" width="10" height="10" rx="2" /> : <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3" />}
                </svg>
              </button>
            )}
            <button type="submit" className="mh-send" disabled={busy || listening || !text.trim()}>
              {t.ask}
            </button>
          </form>
          <p className="mh-note">
            {t.note}{" "}
            {msgs.length > 0 && (
              <button type="button" className="link" onClick={() => setMsgs([])}>
                {t.clear}
              </button>
            )}{" "}
            <button
              type="button"
              className="link"
              onClick={() => {
                savePrefs({ mini: !prefs.mini });
                setOpen(false);
              }}
            >
              {prefs.mini ? (en ? "Show label" : "Показывать подпись") : t.mini}
            </button>
          </p>
        </section>
      )}
      <button
        type="button"
        className={`mira-helper-btn${prefs.mini ? " mini" : ""}${open ? " open" : ""}`}
        onClick={() => {
          setOpen((v) => !v);
          setTimeout(() => field.current?.focus(), 50);
        }}
        aria-expanded={open}
        aria-label={en ? "Ask Mira" : "Спросить Миру"}
        data-cta="mira-helper"
      >
        <MiraAvatar step={open ? 4 : 2} steps={4} size={prefs.mini ? 40 : 34} />
        {!prefs.mini && <span>{en ? "Ask Mira" : "Спросить Миру"}</span>}
      </button>
    </div>
  );
}
