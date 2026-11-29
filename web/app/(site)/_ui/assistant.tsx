"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { MiraAvatar } from "../../designer-chat";
import { assistantQuick, calculate, faq, range } from "@/data/site";

import { scrollToId } from "./chrome";
import { Icon } from "./icons";

type Msg = { me: boolean; text: string; toForm?: boolean };

// Быстрые ответы по готовым текстам сайта. Сложный вопрос помощник передаёт инженеру через заявку.
const KEYWORDS: [RegExp, number][] = [
  [/лучш|дешевл/i, 8],
  [/смет|вырас|дорож|переплат/i, 1],
  [/материал|закуп|чек|поставщ/i, 2],
  [/плох|подв|брак|замен|спор/i, 3],
  [/умн|smart|датчик/i, 4],
  [/онлайн|камер|далек|друг(ом|ой) город|контрол/i, 5],
  [/выезд|замер|эксперт/i, 6],
  [/гаранти/i, 7],
  [/под ключ|всё в одном|все в одном/i, 9],
  [/скрыт|дефект|вскро/i, 0],
  [/плат|оплат|деньг|аванс|резерв/i, 1],
];

function priceAnswer(text: string): string {
  const m = text.match(/(\d{2,3})\s*(м|кв)/i) ?? text.match(/(\d{2,3})/);
  const area = Math.min(250, Math.max(25, m ? Number(m[1]) : 60));
  const r = calculate({ area, tier: "comfort", object: "new", options: ["design"] });
  return `Для ${area} м² в новостройке, уровень «Комфорт» с дизайн-проектом: ориентир ${range(r.low, r.high)}, срок около ${r.days} дней. Точнее — в калькуляторе выше, а смету инженер даст после замера.`;
}

function answer(text: string): Msg {
  if (/стои|цен|сколько|бюджет|₽|руб/i.test(text) && !/выезд|замер|лучш|дешевл/i.test(text)) return { me: false, text: priceAnswer(text) };
  const hit = KEYWORDS.find(([re]) => re.test(text));
  if (hit) return { me: false, text: faq()[hit[1]].a };
  return { me: false, text: "На этот вопрос точно ответит инженер. Оставьте телефон — перезвоним или напишем в мессенджер.", toForm: true };
}

export function Assistant() {
  const [open, setOpen] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([
    {
      me: false,
      text: "Здравствуйте! Я Мира, виртуальный дизайнер Moonra. Отвечу на частые вопросы о ремонте и посчитаю ориентир бюджета. Выберите вопрос или напишите свой.",
    },
  ]);
  const [text, setText] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight, behavior: "smooth" });
  }, [msgs]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const ask = (q: string, reply?: Msg) => setMsgs((m) => [...m, { me: true, text: q }, reply ?? answer(q)]);
  const send = (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    ask(text.trim());
    setText("");
  };

  return (
    <>
      {open && (
        <div className="assist" role="dialog" aria-label="Мира, виртуальный дизайнер">
          <header>
            <MiraAvatar step={1} steps={2} size={28} />
            <b style={{ flex: 1 }}>
              Мира <span style={{ fontWeight: 400, opacity: 0.7 }}>· виртуальный дизайнер</span>
            </b>
            <button type="button" className="chip" style={{ minHeight: 32, padding: "4px 8px" }} onClick={() => setOpen(false)} aria-label="Закрыть">
              <Icon name="x" size={16} />
            </button>
          </header>
          <div className="msgs" ref={box}>
            {msgs.map((m, i) => (
              <div key={i} className={m.me ? "msg me" : "msg"}>
                {m.text}
                {m.toForm && (
                  <div style={{ marginTop: 8 }}>
                    <button
                      type="button"
                      className="btn btn-gold btn-sm"
                      onClick={() => {
                        setOpen(false);
                        scrollToId("zayavka");
                      }}
                    >
                      Оставить телефон
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="quick">
            {assistantQuick.map((q) => (
              <button
                key={q.q}
                type="button"
                onClick={() => ask(q.q, "kind" in q ? { me: false, text: priceAnswer(q.q) } : { me: false, text: faq()[q.faq!].a })}
                data-cta="assistant-quick"
              >
                {q.q}
              </button>
            ))}
          </div>
          <form onSubmit={send}>
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Ваш вопрос" aria-label="Ваш вопрос" maxLength={300} />
            <button type="submit" className="btn btn-gold btn-sm" aria-label="Спросить">
              <Icon name="arrow" size={18} />
            </button>
          </form>
        </div>
      )}
      <button type="button" className="assist-btn" onClick={() => setOpen((v) => !v)} aria-expanded={open} data-cta="assistant-open">
        <Icon name={open ? "x" : "chat"} />
        <span className="lbl">Вопрос по ремонту</span>
      </button>
    </>
  );
}
