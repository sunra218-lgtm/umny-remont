// Партнёрская ссылка: /r/<код>, ?ref=<код> или ?utm_source=partner&utm_content=<код>.
// Код запоминается в браузере и уходит на сервер при первой регистрации (вход по СМС).
// Сервер сам проверяет код и привязывает только нового клиента.

const KEY = "moonra_ref";
// Сколько дней помнить ссылку. Сервер ограничивает это ещё и своими правилами.
const DAYS = 90;
const REF_SOURCES = new Set(["partner", "ref", "referral"]);

export type StoredRef = { code: string; at: number; utm: Record<string, string> };

function clean(code: string | null | undefined): string | null {
  if (!code) return null;
  const c = code.replace(/[\s-]/g, "").toUpperCase();
  return /^[A-Z0-9]{4,20}$/.test(c) ? c : null;
}

export function rememberRef(code: string, utm: Record<string, string> = {}): void {
  const c = clean(code);
  if (!c) return;
  try {
    // Первая ссылка не перезаписывается чужой: клиента привёл тот, кто был первым.
    const prev = readRef();
    if (prev && prev.code !== c) return;
    localStorage.setItem(KEY, JSON.stringify({ code: c, at: Date.now(), utm } satisfies StoredRef));
  } catch {
    // нет доступа к хранилищу — код можно будет ввести вручную в кабинете
  }
}

export function readRef(): StoredRef | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const data = JSON.parse(raw) as StoredRef;
    if (!data.code || Date.now() - data.at > DAYS * 86_400_000) {
      localStorage.removeItem(KEY);
      return null;
    }
    return data;
  } catch {
    return null;
  }
}

export function forgetRef(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // ничего страшного
  }
}

/** Смотрит адрес страницы и запоминает код партнёра, если он там есть. */
export function captureRefFromUrl(): void {
  if (typeof window === "undefined") return;
  const q = new URLSearchParams(window.location.search);
  const utm: Record<string, string> = {};
  for (const k of ["utm_source", "utm_medium", "utm_campaign", "utm_content"]) {
    const v = q.get(k);
    if (v) utm[k] = v.slice(0, 100);
  }
  const code = q.get("ref") ?? (REF_SOURCES.has((q.get("utm_source") ?? "").toLowerCase()) ? q.get("utm_content") : null);
  if (code) rememberRef(code, utm);
}
