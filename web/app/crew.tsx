"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";
import { formatPhone, ROLE_LABELS } from "@/lib/format";
import type { Member, OrgRole } from "@/lib/types";

import { ErrorNote, Loading } from "./components";

type OnboardingItem = { key: string; title: string; done: boolean; hint: string; link: string | null };
type Onboarding = { org_id: string; org_name: string; verified: boolean; items: OnboardingItem[]; open_tasks: number };

/** Руководителю подрядчика на странице «Объекты»: что осталось сделать, чтобы получать заказы и выплаты. */
export function CrewOnboarding({ orgId, hasObjects }: { orgId: string; hasObjects: boolean }) {
  const [data, setData] = useState<Onboarding | null>(null);
  useEffect(() => {
    void api<Onboarding>(`/organizations/${orgId}/onboarding`).then(setData, () => setData(null));
  }, [orgId]);
  if (!data) return null;
  const left = data.items.filter((i) => !i.done);
  // Когда всё готово и объекты уже есть, блок не мешает работе.
  if (left.length === 0 && hasObjects) return null;
  return (
    <section className="card next-step" aria-labelledby="onb-title">
      <h2 id="onb-title">{left.length ? `Первые шаги · ${data.org_name}` : `Всё готово · ${data.org_name}`}</h2>
      {left.length > 0 && (
        <p className="muted">
          Осталось {left.length} из {data.items.length}. Заполненный профиль и портфолио помогают заказчику выбрать именно вас.
        </p>
      )}
      <ul className="list onboarding">
        {data.items.map((i) => (
          <li key={i.key}>
            <div>
              <b>
                <span aria-hidden="true" className={i.done ? "ok" : "muted"}>
                  {i.done ? "✓ " : "○ "}
                </span>
                {i.title}
                <span className="sr-only">{i.done ? " — готово" : " — не сделано"}</span>
              </b>
              {!i.done && <div className="muted small">{i.hint}</div>}
            </div>
            {!i.done && i.link && (
              <Link className="button secondary small" href={i.link}>
                Заполнить
              </Link>
            )}
          </li>
        ))}
      </ul>
      {data.verified ? (
        <p style={{ marginTop: 12 }}>
          <Link className="button primary" href="/market">
            {data.open_tasks ? `Заказы для вас: ${data.open_tasks}` : "Смотреть заказы"}
          </Link>
        </p>
      ) : (
        <p className="small" style={{ marginTop: 12 }}>
          Пока идёт проверка, заполните профиль и портфолио: после проверки заказчики сразу увидят вас в каталоге.
        </p>
      )}
    </section>
  );
}

const TEAM_ROLES: OrgRole[] = ["foreman", "estimator", "contractor_admin"];

/** Руководитель подрядчика сам добавляет прорабов и сметчиков по номеру телефона. */
export function TeamSection({ orgId, orgName, meId }: { orgId: string; orgName: string; meId: string }) {
  const [members, setMembers] = useState<Member[] | null>(null);
  const [phone, setPhone] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<OrgRole>("foreman");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setMembers(await api<Member[]>(`/organizations/${orgId}/members`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [orgId]);
  useEffect(() => void load(), [load]);

  async function add(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setNote(null);
    setBusy(true);
    try {
      await api(`/organizations/${orgId}/members`, { method: "POST", body: { phone, role, full_name: name.trim() || null } });
      setNote(
        role === "foreman"
          ? "Прораб добавлен. Назначьте его на объект и отправьте ссылку для входа со страницы объекта."
          : "Сотрудник добавлен: мы отправили ему СМС, вход — по номеру телефона.",
      );
      setPhone("");
      setName("");
      await load();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(m: Member) {
    setError(null);
    setNote(null);
    try {
      await api(`/organizations/${orgId}/members/${m.id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card" id="team">
      <h2>Команда · {orgName}</h2>
      <p className="muted">
        Прораб снимает фото и ведёт план дня с телефона, сметчик составляет сметы. Добавьте их по номеру телефона.
      </p>
      {members === null ? (
        error ? null : <Loading />
      ) : (
        <ul className="list">
          {members.map((m) => (
            <li key={m.id}>
              <div>
                <b>{m.full_name || formatPhone(m.phone)}</b>
                <div className="muted">
                  {ROLE_LABELS[m.role]} · {formatPhone(m.phone)}
                </div>
              </div>
              {m.user_id !== meId && (
                <button type="button" className="secondary small" onClick={() => void remove(m)}>
                  Убрать
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={add} className="grid2 boxed">
        <div>
          <label htmlFor="team-phone">Телефон</label>
          <input id="team-phone" type="tel" inputMode="tel" value={phone} placeholder="+7 900 000-00-00" onChange={(e) => setPhone(e.target.value)} />
        </div>
        <div>
          <label htmlFor="team-name">Имя</label>
          <input id="team-name" value={name} autoComplete="off" onChange={(e) => setName(e.target.value)} />
        </div>
        <div>
          <label htmlFor="team-role">Роль</label>
          <select id="team-role" value={role} onChange={(e) => setRole(e.target.value as OrgRole)}>
            {TEAM_ROLES.map((r) => (
              <option key={r} value={r}>
                {ROLE_LABELS[r]}
              </option>
            ))}
          </select>
        </div>
        <div className="row end">
          <button type="submit" className="primary" disabled={busy || phone.replace(/\D/g, "").length < 10}>
            Добавить в команду
          </button>
        </div>
      </form>
      {note && (
        <p className="ok" role="status">
          {note}
        </p>
      )}
      <ErrorNote text={error} />
    </section>
  );
}
