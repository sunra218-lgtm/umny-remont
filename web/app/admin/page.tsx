"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api, download, errorText } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { OBJECT_STATUS_LABELS, DISPUTE_OUTCOME_LABELS, DISPUTE_STATUS_LABELS, formatDate, formatPhone, ORG_TYPE_LABELS, parseRub, ROLE_LABELS, ROLES_BY_ORG_TYPE, rub, STAGE_TYPE_LABELS } from "@/lib/format";
import type { AdminUser, Dispute, Kpi, ModeStats, AuditEntry, ChecklistTemplate, Member, Org, OrgRole, OrgType, Page, PriceItem } from "@/lib/types";

import { ErrorNote, Loading, Shell } from "../components";

import { AiTab } from "./ai-tab";
import { HelperTab } from "./helper-tab";
import { BrandTab } from "./brand-tab";
import { DesignContentTab } from "./design-content-tab";
import { FunctionsTab } from "./functions-tab";
import { IntakeSwitch } from "./intake-switch";
import { FactoryTab } from "./factory-tab";
import { MoveinTab } from "./movein-tab";
import { NadzorTab } from "./nadzor-tab";
import { PartnersTab } from "./partners-tab";
import { PaymentsTab } from "./payments-tab";
import { StoreMailTab } from "./store-mail-tab";
import { PurchasesSettingsCard } from "./purchases-settings";

type Tab = "pilot" | "functions" | "payments" | "design" | "movein" | "nadzor" | "partners" | "storemail" | "brand" | "ai" | "helper" | "factory" | "leads" | "orgs" | "disputes" | "catalog" | "checklists" | "users" | "audit";

export default function AdminPage() {
  const { me, loading } = useRequireAuth({ admin: true });
  const [tab, setTab] = useState<Tab>("pilot");
  const [orgDraft, setOrgDraft] = useState<Lead | null>(null);
  if (loading || !me?.is_platform_admin) return <Shell><Loading /></Shell>;
  return (
    <Shell wide>
      <h1>Администрирование</h1>
      <div className="tabs" role="tablist">
        {(
          [
            ["pilot", "Пилот"],
            ["functions", "Функции"],
            ["payments", "Оплата"],
            ["design", "Дизайн и контент"],
            ["movein", "Заезжай и живи"],
            ["nadzor", "Надзор и CRM"],
            ["partners", "Партнёры"],
            ["storemail", "Письма магазинам"],
            ["brand", "Фирменный стиль"],
            ["ai", "Нейросети"],
            ["helper", "Мира-помощник"],
            ["factory", "Контент-завод"],
            ["leads", "Заявки с сайта"],
            ["orgs", "Организации"],
            ["disputes", "Споры"],
            ["catalog", "Справочник расценок"],
            ["checklists", "Чек-листы фото"],
            ["users", "Пользователи"],
            ["audit", "Журнал действий"],
          ] as [Tab, string][]
        ).map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} className={tab === key ? "tab active" : "tab"} onClick={() => setTab(key)}>
            {label}
          </button>
        ))}
      </div>
      {tab === "pilot" && <PilotTab />}
      {tab === "functions" && <FunctionsTab />}
      {tab === "payments" && <PaymentsTab />}
      {tab === "design" && <DesignContentTab />}
      {tab === "movein" && <MoveinTab />}
      {tab === "nadzor" && <NadzorTab />}
      {tab === "partners" && <PartnersTab />}
      {tab === "storemail" && <StoreMailTab />}
      {tab === "brand" && <BrandTab />}
      {tab === "ai" && <AiTab />}
      {tab === "helper" && <HelperTab />}
      {tab === "factory" && <FactoryTab />}
      {tab === "leads" && <IntakeSwitch />}
      {tab === "leads" && (
        <LeadsTab
          onConnect={(lead) => {
            setOrgDraft(lead);
            setTab("orgs");
          }}
        />
      )}
      {tab === "orgs" && <OrgsTab draft={orgDraft} onDraftUsed={() => setOrgDraft(null)} />}
      {tab === "disputes" && <DisputesTab />}
      {tab === "catalog" && <PurchasesSettingsCard />}
      {tab === "catalog" && <CatalogTab />}
      {tab === "checklists" && <ChecklistsTab />}
      {tab === "users" && <UsersTab />}
      {tab === "audit" && <AuditTab />}
    </Shell>
  );
}

type Lead = {
  id: string;
  created_at: string;
  audience: "client" | "builder" | "partner" | "investor";
  name: string;
  phone: string;
  channel: string;
  company: string | null;
  message: string | null;
  details: Record<string, string>;
  page: string | null;
  status: "new" | "in_work" | "done" | "spam";
};

const LEAD_AUDIENCE: Record<Lead["audience"], string> = { client: "Заказчик", builder: "Бригада", partner: "Партнёр", investor: "Инвестор" };
const LEAD_STATUS: Record<Lead["status"], string> = { new: "Новая", in_work: "В работе", done: "Закрыта", spam: "Спам" };
const LEAD_CHANNEL: Record<string, string> = { telegram: "Telegram", whatsapp: "WhatsApp", call: "Звонок" };

function LeadsTab({ onConnect }: { onConnect: (lead: Lead) => void }) {
  const [audience, setAudience] = useState("");
  const [status, setStatus] = useState("");
  const [leads, setLeads] = useState<Lead[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const params = new URLSearchParams({ limit: "200" });
      if (audience) params.set("audience", audience);
      if (status) params.set("status", status);
      setLeads((await api<Page<Lead>>(`/admin/leads?${params}`)).items);
    } catch (err) {
      setError(errorText(err));
    }
  }, [audience, status]);
  useEffect(() => {
    void load();
  }, [load]);

  async function setLeadStatus(lead: Lead, next: Lead["status"]) {
    setError(null);
    try {
      await api(`/admin/leads/${lead.id}/status`, { method: "POST", body: { status: next } });
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card">
      <div className="grid2">
        <div>
          <label htmlFor="lead-aud">Кто оставил</label>
          <select id="lead-aud" value={audience} onChange={(e) => setAudience(e.target.value)}>
            <option value="">Все</option>
            {Object.entries(LEAD_AUDIENCE).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="lead-st">Статус</label>
          <select id="lead-st" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Все</option>
            {Object.entries(LEAD_STATUS).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
        </div>
      </div>
      <ErrorNote text={error} />
      {leads === null ? (
        <Loading />
      ) : leads.length === 0 ? (
        <p className="empty">Заявок пока нет. Они появятся здесь, когда посетители заполнят форму на сайте.</p>
      ) : (
        <div className="table-wrap"><table>
          <thead>
            <tr>
              <th>Когда</th>
              <th>Кто</th>
              <th>Контакт</th>
              <th>Подробности</th>
              <th>Статус</th>
            </tr>
          </thead>
          <tbody>
            {leads.map((l) => (
              <tr key={l.id}>
                <td className="nowrap">{formatDate(l.created_at)}</td>
                <td>
                  {LEAD_AUDIENCE[l.audience]}
                  {l.company && <div className="muted">{l.company}</div>}
                </td>
                <td className="nowrap">
                  {l.name}
                  <div><a href={`tel:${l.phone}`}>{formatPhone(l.phone)}</a></div>
                  <div className="muted">{LEAD_CHANNEL[l.channel] ?? l.channel}</div>
                </td>
                <td>
                  {Object.entries(l.details).map(([k, v]) => (
                    <div key={k}><span className="muted">{k}:</span> {String(v)}</div>
                  ))}
                  {l.message && <div>{l.message}</div>}
                </td>
                <td>
                  <select value={l.status} onChange={(e) => void setLeadStatus(l, e.target.value as Lead["status"])} aria-label="Статус заявки">
                    {Object.entries(LEAD_STATUS).map(([k, v]) => (
                      <option key={k} value={k}>{v}</option>
                    ))}
                  </select>
                  {l.audience === "builder" && l.status !== "spam" && (
                    <button
                      type="button"
                      className="secondary small"
                      style={{ marginTop: 8 }}
                      onClick={() => {
                        if (l.status === "new") void setLeadStatus(l, "in_work");
                        onConnect(l);
                      }}
                    >
                      Подключить подрядчиком
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </section>
  );
}

const EMPTY_ORG = { type: "contractor" as OrgType, inn: "", legal_name: "", ogrn: "", kpp: "", bank_bik: "", bank_account: "" };

function OrgsTab({ draft, onDraftUsed }: { draft: Lead | null; onDraftUsed: () => void }) {
  const [orgs, setOrgs] = useState<Org[] | null>(null);
  const [selected, setSelected] = useState<Org | null>(null);
  const [creating, setCreating] = useState(Boolean(draft));
  const [form, setForm] = useState(draft ? { ...EMPTY_ORG, legal_name: draft.company || draft.name } : EMPTY_ORG);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setOrgs((await api<Page<Org>>("/organizations?limit=200")).items);
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => void load(), [load]);

  async function create(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim() || null]));
    try {
      const org = await api<Org>("/organizations", { method: "POST", body });
      if (draft) {
        // Кто оставил заявку — руководитель новой организации, ему уйдёт СМС со входом.
        await api(`/organizations/${org.id}/members`, {
          method: "POST",
          body: { phone: draft.phone, role: "contractor_admin", full_name: draft.name },
        });
        onDraftUsed();
      }
      setForm(EMPTY_ORG);
      setCreating(false);
      await load();
      setSelected(org);
    } catch (err) {
      setError(errorText(err));
    }
  }

  const field = (key: keyof typeof EMPTY_ORG, label: string, hint?: string) => (
    <div>
      <label htmlFor={`org-${key}`}>{label}</label>
      <input id={`org-${key}`} value={form[key]} placeholder={hint} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </div>
  );

  return (
    <div className="split">
      <section className="card">
        <div className="row between">
          <h2>Организации</h2>
          {!creating && (
            <button className="primary small" onClick={() => setCreating(true)}>
              Добавить организацию
            </button>
          )}
        </div>
        {creating && (
          <form onSubmit={create} className="grid2 boxed">
            {draft && (
              <p className="muted small" style={{ gridColumn: "1 / -1" }}>
                По заявке: {draft.name}, {formatPhone(draft.phone)}. Он станет руководителем организации и получит СМС со входом. Проверьте
                документы, затем отметьте организацию проверенной.
              </p>
            )}
            <div>
              <label htmlFor="org-type">Тип</label>
              <select id="org-type" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value as OrgType })}>
                <option value="contractor">Подрядчик</option>
                <option value="supplier">Поставщик</option>
              </select>
            </div>
            {field("legal_name", "Название", "ООО «Ремонт»")}
            {field("inn", "ИНН", "10 или 12 цифр")}
            {field("ogrn", "ОГРН / ОГРНИП")}
            {field("kpp", "КПП")}
            {field("bank_bik", "БИК банка")}
            {field("bank_account", "Расчётный счёт", "20 цифр")}
            <div className="row">
              <button type="submit" className="primary">Сохранить организацию</button>
              <button type="button" className="secondary" onClick={() => { setCreating(false); setError(null); onDraftUsed(); }}>
                Отменить
              </button>
            </div>
          </form>
        )}
        <ErrorNote text={error} />
        {orgs === null ? (
          <Loading />
        ) : orgs.length === 0 ? (
          <div className="empty">
            <p>Организаций пока нет.</p>
            <p className="muted">Добавьте первого подрядчика или поставщика, чтобы пригласить их сотрудников.</p>
          </div>
        ) : (
          <div className="table-wrap"><table>
            <thead>
              <tr>
                <th>Название</th>
                <th>Тип</th>
                <th>ИНН</th>
                <th>Проверка</th>
              </tr>
            </thead>
            <tbody>
              {orgs.map((o) => (
                <tr key={o.id} className={selected?.id === o.id ? "selected" : undefined} onClick={() => setSelected(o)}>
                  <td>
                    <button className="link">{o.legal_name}</button>
                  </td>
                  <td>{ORG_TYPE_LABELS[o.type]}</td>
                  <td>{o.inn}</td>
                  <td>{o.verified_at ? <span className="ok">Проверена</span> : <span className="muted">Нет</span>}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
      </section>
      {selected && (
        <OrgDetail
          key={selected.id}
          org={selected}
          onChanged={async (org) => {
            setSelected(org);
            await load();
          }}
        />
      )}
    </div>
  );
}

function OrgDetail({ org, onChanged }: { org: Org; onChanged: (org: Org) => Promise<void> }) {
  const roles = ROLES_BY_ORG_TYPE[org.type];
  const [members, setMembers] = useState<Member[] | null>(null);
  const [phone, setPhone] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<OrgRole>(roles[0]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setMembers(await api<Member[]>(`/organizations/${org.id}/members`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [org.id]);
  useEffect(() => void load(), [load]);

  async function add(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api(`/organizations/${org.id}/members`, { method: "POST", body: { phone, role, full_name: name || null } });
      setPhone("");
      setName("");
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function remove(m: Member) {
    setError(null);
    try {
      await api(`/organizations/${org.id}/members/${m.id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function verify() {
    try {
      await onChanged(await api<Org>(`/organizations/${org.id}/verify`, { method: "POST" }));
    } catch (err) {
      setError(errorText(err));
    }
  }

  const initialPay = { bank_bik: org.bank_bik ?? "", bank_account: org.bank_account ?? "", bank_partner_id: org.bank_partner_id ?? "" };
  const [pay, setPay] = useState(initialPay);
  useEffect(
    () => setPay({ bank_bik: org.bank_bik ?? "", bank_account: org.bank_account ?? "", bank_partner_id: org.bank_partner_id ?? "" }),
    [org.bank_bik, org.bank_account, org.bank_partner_id],
  );
  const payChanged = (Object.keys(pay) as (keyof typeof pay)[]).some((k) => pay[k].trim() !== initialPay[k]);
  async function savePay(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const body = Object.fromEntries(
      (Object.keys(pay) as (keyof typeof pay)[]).filter((k) => pay[k].trim() !== initialPay[k]).map((k) => [k, pay[k].trim() || null]),
    );
    // Счёт проверяется вместе с БИК — отправляем их парой.
    if ("bank_account" in body || "bank_bik" in body) {
      body.bank_bik = pay.bank_bik.trim() || null;
      body.bank_account = pay.bank_account.trim() || null;
    }
    try {
      await onChanged(await api<Org>(`/organizations/${org.id}`, { method: "PATCH", body }));
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card">
      <div className="row between">
        <h2>{org.legal_name}</h2>
        {org.type !== "platform" && !org.verified_at && (
          <button className="secondary small" onClick={() => void verify()}>
            Отметить как проверенную
          </button>
        )}
      </div>
      <dl className="facts">
        <dt>Тип</dt>
        <dd>{ORG_TYPE_LABELS[org.type]}</dd>
        <dt>ИНН</dt>
        <dd>{org.inn}</dd>
        {org.ogrn && (<><dt>ОГРН</dt><dd>{org.ogrn}</dd></>)}
        {org.kpp && (<><dt>КПП</dt><dd>{org.kpp}</dd></>)}
        {org.bank_account && (<><dt>Счёт</dt><dd>{org.bank_account}, БИК {org.bank_bik}</dd></>)}
      </dl>

      {(org.type === "contractor" || org.type === "supplier") && (
        <form onSubmit={savePay} className="grid2 boxed">
          <h3 style={{ gridColumn: "1 / -1", margin: 0 }}>Выплаты</h3>
          <div>
            <label htmlFor="o-bik">БИК банка</label>
            <input id="o-bik" inputMode="numeric" value={pay.bank_bik} maxLength={9} onChange={(e) => setPay({ ...pay, bank_bik: e.target.value })} />
          </div>
          <div>
            <label htmlFor="o-acc">Расчётный счёт</label>
            <input id="o-acc" inputMode="numeric" value={pay.bank_account} maxLength={20} onChange={(e) => setPay({ ...pay, bank_account: e.target.value })} />
          </div>
          <div>
            <label htmlFor="o-partner">Код получателя в банке</label>
            <input id="o-partner" value={pay.bank_partner_id} maxLength={64} onChange={(e) => setPay({ ...pay, bank_partner_id: e.target.value })} />
            <p className="muted small">
              Банк выдаёт код после регистрации организации для выплат по реквизитам выше. Без кода деньги по актам не уходят, а у
              подрядчика в «Первых шагах» горит пункт «Реквизиты для выплат».
            </p>
          </div>
          <div className="row end">
            <button type="submit" className="secondary" disabled={!payChanged}>
              Сохранить
            </button>
          </div>
        </form>
      )}

      <h3>Сотрудники</h3>
      {members === null ? (
        <Loading />
      ) : members.length === 0 ? (
        <p className="muted">Сотрудников пока нет. Добавьте руководителя по номеру телефона, дальше он пригласит команду сам.</p>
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
              <button className="secondary small" onClick={() => void remove(m)}>
                Убрать
              </button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={add} className="grid2 boxed">
        <div>
          <label htmlFor="m-phone">Телефон сотрудника</label>
          <input id="m-phone" type="tel" value={phone} placeholder="+7 900 000-00-00" onChange={(e) => setPhone(e.target.value)} />
        </div>
        <div>
          <label htmlFor="m-name">Имя (необязательно)</label>
          <input id="m-name" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div>
          <label htmlFor="m-role">Роль</label>
          <select id="m-role" value={role} onChange={(e) => setRole(e.target.value as OrgRole)}>
            {roles.map((r) => (
              <option key={r} value={r}>
                {ROLE_LABELS[r]}
              </option>
            ))}
          </select>
        </div>
        <div className="row end">
          <button type="submit" className="primary">Добавить сотрудника</button>
        </div>
      </form>
      <ErrorNote text={error} />
    </section>
  );
}

/** Телефон ищем по цифрам без кода страны, остальное — как есть. */
function searchQuery(raw: string): string {
  const q = raw.trim();
  if (!/^[\d\s()+-]+$/.test(q)) return q;
  const digits = q.replace(/\D/g, "");
  return digits.length === 11 && /^[78]/.test(digits) ? digits.slice(1) : digits;
}

function UsersTab() {
  const [q, setQ] = useState("");
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (query: string) => {
    try {
      const params = query ? `?q=${encodeURIComponent(query)}&limit=100` : "?limit=100";
      setUsers((await api<Page<AdminUser>>(`/admin/users${params}`)).items);
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => {
    const t = setTimeout(() => void load(searchQuery(q)), 250);
    return () => clearTimeout(t);
  }, [q, load]);

  async function toggle(u: AdminUser) {
    setError(null);
    try {
      await api(`/admin/users/${u.id}/${u.blocked_at ? "unblock" : "block"}`, { method: "POST" });
      await load(searchQuery(q));
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card">
      <label htmlFor="user-q">Поиск по телефону, имени или e-mail</label>
      <input id="user-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Например, 916 123" />
      <ErrorNote text={error} />
      {users === null ? (
        <Loading />
      ) : users.length === 0 ? (
        <p className="empty">Никого не нашли. Попробуйте другой запрос.</p>
      ) : (
        <div className="table-wrap"><table>
          <thead>
            <tr>
              <th>Телефон</th>
              <th>Имя</th>
              <th>Зарегистрирован</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{formatPhone(u.phone)}</td>
                <td>{u.full_name ?? <span className="muted">не указано</span>}</td>
                <td>{formatDate(u.created_at)}</td>
                <td className="end">
                  <button className={u.blocked_at ? "secondary small" : "danger small"} onClick={() => void toggle(u)}>
                    {u.blocked_at ? "Разблокировать" : `Заблокировать ${formatPhone(u.phone)}`}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </section>
  );
}

const ACTION_LABELS: Record<string, string> = {
  "user.registered": "Регистрация",
  "user.invited": "Приглашён по телефону",
  "user.updated": "Изменён профиль",
  "user.blocked": "Пользователь заблокирован",
  "user.unblocked": "Пользователь разблокирован",
  "auth.login": "Вход",
  "auth.logout": "Выход",
  "auth.device_revoked": "Завершён сеанс на устройстве",
  "organization.created": "Добавлена организация",
  "organization.updated": "Изменены реквизиты",
  "organization.verified": "Организация проверена",
  "org_member.added": "Добавлен сотрудник",
  "org_member.removed": "Убран сотрудник",
  "consent.granted.pd_processing": "Согласие на обработку ПДн",
  "consent.granted.marketing": "Согласие на рассылки",
  "consent.revoked.marketing": "Отзыв согласия на рассылки",
  "object.created": "Добавлен объект",
  "object.updated": "Изменён объект",
  "object.cancelled": "Объект отменён",
  "object.status_changed": "Сменился статус объекта",
  "object.contractor_set": "Назначен подрядчик",
  "object.assignment_added": "Назначен сотрудник на объект",
  "object.assignment_removed": "Сотрудник снят с объекта",
  "service_order.created": "Заказан выезд",
  "service_order.scheduled": "Выезд назначен",
  "service_order.paid": "Выезд оплачен",
  "service_order.completed": "Выезд выполнен",
  "service_order.cancelled": "Выезд отменён",
  "stage.created": "Добавлен этап",
  "stage.updated": "Изменён этап",
  "stage.deleted": "Удалён этап",
  "estimate.created": "Создана версия сметы",
  "estimate.updated": "Изменён резерв сметы",
  "estimate.deleted": "Удалён черновик сметы",
  "estimate.item_added": "Добавлена позиция сметы",
  "estimate.item_updated": "Изменена позиция сметы",
  "estimate.item_deleted": "Удалена позиция сметы",
  "estimate.imported": "Смета загружена из Excel",
  "estimate.submitted": "Смета отправлена заказчику",
  "estimate.approved": "Смета утверждена заказчиком",
  "price_item.created": "Добавлена расценка",
  "price_item.updated": "Изменена расценка",
};

function AuditTab() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (from: string | null) => {
    try {
      const page = await api<Page<AuditEntry>>(`/admin/audit-logs?limit=50${from ? `&cursor=${from}` : ""}`);
      setEntries((prev) => (from ? [...prev, ...page.items] : page.items));
      setCursor(page.next_cursor);
      setLoaded(true);
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => void load(null), [load]);

  return (
    <section className="card">
      <p className="muted">Каждое действие записывается сюда навсегда: записи нельзя изменить или удалить.</p>
      <ErrorNote text={error} />
      {!loaded ? (
        <Loading />
      ) : (
        <div className="table-wrap"><table>
          <thead>
            <tr>
              <th>Когда</th>
              <th>Действие</th>
              <th>Кто</th>
              <th>Подробности</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((e) => (
              <tr key={e.id}>
                <td className="nowrap">{formatDate(e.created_at)}</td>
                <td>{ACTION_LABELS[e.action] ?? e.action}</td>
                <td className="mono">{e.is_system ? "система" : e.actor_id?.slice(-8) ?? "—"}</td>
                <td className="mono small">{e.new_val ? JSON.stringify(e.new_val) : ""}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      {cursor && (
        <button className="secondary" onClick={() => void load(cursor)}>
          Показать ещё
        </button>
      )}
    </section>
  );
}

const EMPTY_PRICE = { category: "work", stage_type: "", title: "", unit: "", price: "" };

function CatalogTab() {
  const [items, setItems] = useState<PriceItem[] | null>(null);
  const [form, setForm] = useState(EMPTY_PRICE);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setItems(await api<PriceItem[]>("/price-items?include_inactive=true"));
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => void load(), [load]);

  async function add(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api("/price-items", {
        method: "POST",
        body: {
          category: form.category,
          stage_type: form.stage_type.trim() || null,
          title: form.title,
          unit: form.unit,
          unit_price_kop: parseRub(form.price),
        },
      });
      setForm(EMPTY_PRICE);
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function patch(item: PriceItem, body: Record<string, unknown>) {
    setError(null);
    try {
      await api(`/price-items/${item.id}`, { method: "PATCH", body });
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card">
      <p className="muted">Расценки, из которых сметчики собирают сметы. Изменение цены не меняет уже составленные сметы.</p>
      <form onSubmit={add} className="grid2 boxed">
        <div>
          <label htmlFor="p-title">Наименование</label>
          <input id="p-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </div>
        <div>
          <label htmlFor="p-cat">Тип</label>
          <select id="p-cat" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option value="work">Работа</option>
            <option value="material">Материал</option>
          </select>
        </div>
        <div>
          <label htmlFor="p-stage">Вид этапа</label>
          <input id="p-stage" value={form.stage_type} onChange={(e) => setForm({ ...form, stage_type: e.target.value })} placeholder="electric, tiling…" />
        </div>
        <div>
          <label htmlFor="p-unit">Единица</label>
          <input id="p-unit" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} placeholder="м²" />
        </div>
        <div>
          <label htmlFor="p-price">Цена, ₽</label>
          <input id="p-price" inputMode="decimal" value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} />
        </div>
        <div className="row end">
          <button type="submit" className="primary" disabled={!form.title || !form.unit || parseRub(form.price) === null}>
            Добавить расценку
          </button>
        </div>
      </form>
      <ErrorNote text={error} />
      {items === null ? (
        <Loading />
      ) : items.length === 0 ? (
        <p className="empty muted">Справочник пуст. Добавьте первую расценку.</p>
      ) : (
        <div className="table-wrap"><table>
          <thead>
            <tr>
              <th>Наименование</th>
              <th>Вид этапа</th>
              <th className="num">Цена</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {items.map((p) => (
              <tr key={p.id} style={p.is_active ? undefined : { opacity: 0.55 }}>
                <td>
                  {p.title}
                  {p.category === "material" && <span className="badge">материал</span>}
                </td>
                <td className="muted">{p.stage_type ?? "—"}</td>
                <td className="num">
                  {rub(p.unit_price_kop)} / {p.unit}
                </td>
                <td className="end">
                  <button className="secondary small" onClick={() => void patch(p, { is_active: !p.is_active })}>
                    {p.is_active ? "Скрыть" : "Вернуть"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </section>
  );
}

type DraftItem = { id?: string; title: string; required_angle: string; photo_required: boolean };
type Draft = { id?: string; stage_type: string; title: string; items: DraftItem[] };

function ChecklistsTab() {
  const [templates, setTemplates] = useState<ChecklistTemplate[] | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const load = useCallback(async () => {
    try {
      setTemplates(await api<ChecklistTemplate[]>("/checklist-templates"));
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => void load(), [load]);

  function edit(t: ChecklistTemplate) {
    setSaved(false);
    setError(null);
    setDraft({
      id: t.id,
      stage_type: t.stage_type,
      title: t.title,
      items: t.items.map((i) => ({ id: i.id, title: i.title, required_angle: i.required_angle ?? "", photo_required: i.photo_required })),
    });
  }

  function setItem(index: number, patch: Partial<DraftItem>) {
    if (!draft) return;
    setDraft({ ...draft, items: draft.items.map((it, i) => (i === index ? { ...it, ...patch } : it)) });
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!draft) return;
    setError(null);
    const body = {
      stage_type: draft.stage_type,
      title: draft.title,
      items: draft.items
        .filter((i) => i.title.trim())
        .map((i) => ({ id: i.id, title: i.title.trim(), required_angle: i.required_angle.trim() || null, photo_required: i.photo_required })),
    };
    try {
      if (draft.id) await api(`/checklist-templates/${draft.id}`, { method: "PUT", body });
      else await api("/checklist-templates", { method: "POST", body });
      setDraft(null);
      setSaved(true);
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  const free = Object.keys(STAGE_TYPE_LABELS).filter((code) => !templates?.some((t) => t.stage_type === code));
  if (templates === null) return error ? <ErrorNote text={error} /> : <Loading />;
  return (
    <section className="card">
      <p className="muted">
        Чек-лист подбирается к этапу по виду работ. Прораб видит пункты при съёмке, инженер — какие ракурсы не сняты.
      </p>
      {saved && <p className="ok">Чек-лист сохранён.</p>}
      {draft ? (
        <form onSubmit={save} className="boxed">
          <div className="grid2">
            <div>
              <label htmlFor="cl-type">Вид работ</label>
              <select id="cl-type" value={draft.stage_type} disabled={Boolean(draft.id)} onChange={(e) => setDraft({ ...draft, stage_type: e.target.value })}>
                {(draft.id ? [draft.stage_type] : free).map((code) => (
                  <option key={code} value={code}>
                    {STAGE_TYPE_LABELS[code] ?? code}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="cl-title">Название</label>
              <input id="cl-title" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
            </div>
          </div>
          <h3>Пункты</h3>
          {draft.items.map((it, index) => (
            <div key={it.id ?? `new-${index}`} className="grid2 boxed">
              <div>
                <label htmlFor={`cl-i-${index}`}>Что снять</label>
                <input id={`cl-i-${index}`} value={it.title} onChange={(e) => setItem(index, { title: e.target.value })} />
              </div>
              <div>
                <label htmlFor={`cl-a-${index}`}>Подсказка по ракурсу</label>
                <input id={`cl-a-${index}`} value={it.required_angle} onChange={(e) => setItem(index, { required_angle: e.target.value })} />
              </div>
              <label className="check">
                <input type="checkbox" checked={it.photo_required} onChange={(e) => setItem(index, { photo_required: e.target.checked })} />
                <span>Фото обязательно</span>
              </label>
              <div className="row">
                <button type="button" className="secondary small" onClick={() => setDraft({ ...draft, items: draft.items.filter((_, i) => i !== index) })}>
                  Убрать пункт «{it.title || "без названия"}»
                </button>
              </div>
            </div>
          ))}
          <div className="row">
            <button type="button" className="secondary" onClick={() => setDraft({ ...draft, items: [...draft.items, { title: "", required_angle: "", photo_required: true }] })}>
              Добавить пункт
            </button>
            <button type="submit" className="primary" disabled={!draft.title.trim() || !draft.items.some((i) => i.title.trim())}>
              Сохранить чек-лист
            </button>
            <button type="button" className="secondary" onClick={() => setDraft(null)}>
              Отмена
            </button>
          </div>
          <ErrorNote text={error} />
        </form>
      ) : (
        <>
          <ul className="list">
            {templates.map((t) => (
              <li key={t.id}>
                <div>
                  <b>{t.stage_type_title}</b>
                  <div className="muted">
                    {t.title} · пунктов: {t.items.length}, обязательных фото: {t.items.filter((i) => i.photo_required).length}
                  </div>
                </div>
                <button className="secondary small" onClick={() => edit(t)}>
                  Изменить
                </button>
              </li>
            ))}
          </ul>
          {free.length > 0 && (
            <button
              className="secondary"
              onClick={() => {
                setSaved(false);
                setDraft({ stage_type: free[0], title: STAGE_TYPE_LABELS[free[0]], items: [{ title: "", required_angle: "", photo_required: true }] });
              }}
            >
              Новый чек-лист
            </button>
          )}
          <ErrorNote text={error} />
        </>
      )}
    </section>
  );
}

function DisputesTab() {
  const [items, setItems] = useState<Dispute[] | null>(null);
  const [all, setAll] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<Dispute[]>(`/disputes?open_only=${!all}`)
      .then(setItems)
      .catch((err) => setError(errorText(err)));
  }, [all]);
  return (
    <section className="card">
      <div className="row between">
        <h2>Споры</h2>
        <label className="check">
          <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />
          Показать закрытые
        </label>
      </div>
      <ErrorNote text={error} />
      {items === null ? (
        <Loading />
      ) : items.length === 0 ? (
        <p className="muted">{all ? "Споров ещё не было." : "Открытых споров нет."}</p>
      ) : (
        <ul className="list">
          {items.map((d) => (
            <li key={d.id}>
              <div>
                <b>
                  {d.address}, этап «{d.stage_title}»
                </b>
                <div className="muted small">
                  {DISPUTE_STATUS_LABELS[d.status]} · {d.opened_by_name}, {formatDate(d.created_at)}
                  {d.outcome ? ` · ${DISPUTE_OUTCOME_LABELS[d.outcome]}` : ""}
                </div>
                <div className="small">{d.reason}</div>
              </div>
              {d.stage_id && (
                <Link className="button secondary" href={`/stages/${d.stage_id}`}>
                  {d.status === "open" || d.status === "in_review" ? "Разобрать" : "Открыть"}
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function PilotTab() {
  const [kpi, setKpi] = useState<Kpi | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<Kpi>("/admin/kpi")
      .then(setKpi)
      .catch((err) => setError(errorText(err)));
  }, []);
  if (error) return <ErrorNote text={error} />;
  if (!kpi) return <Loading />;
  return (
    <>
      <section className="card">
        <h2>Цели Gate 1</h2>
        <ul className="kpi">
          {kpi.metrics.map((m) => (
            <li key={m.key} className={m.ok ? "kpi-ok" : undefined}>
              <div className="kpi-value">
                {m.value.toLocaleString("ru-RU")}
                <span className="muted"> / {m.target.toLocaleString("ru-RU")} {m.unit}</span>
              </div>
              <div>
                <b>{m.title}</b> {m.ok ? <span className="status status-approved">выполнено</span> : null}
              </div>
              {m.note && <div className="muted small">{m.note}</div>}
            </li>
          ))}
        </ul>
        <div className="row between">
          <p className="muted small">Обновлено {formatDate(kpi.generated_at)}</p>
          <button className="secondary small" onClick={() => void download("/admin/kpi.csv").catch((err) => setError(errorText(err)))}>
            Скачать отчёт для Excel
          </button>
        </div>
      </section>
      {kpi.modes && kpi.modes.length > 0 && (
        <section className="card">
          <h2>Подбор платформой или маркетплейс</h2>
          <p className="muted small">Режим выбирается на каждом объекте. Сравниваем, где подрядчик находится быстрее и чаще доходит до работ.</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Показатель</th>
                  {kpi.modes.map((m) => (
                    <th key={m.mode}>{m.title}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(
                  [
                    ["Объектов", (m: ModeStats) => String(m.objects)],
                    ["Подрядчик найден", (m: ModeStats) => `${m.with_contractor} (${m.contractor_pct} %)`],
                    ["Часов до подрядчика (медиана)", (m: ModeStats) => (m.hours_to_contractor ?? "—").toString()],
                    ["Дошли до работ", (m: ModeStats) => `${m.reached_work} (${m.reached_work_pct} %)`],
                    ["Откликов на заявку", (m: ModeStats) => (m.bids_per_task ?? "—").toString()],
                    ["Заявок без откликов", (m: ModeStats) => (m.tasks_without_bids ?? "—").toString()],
                    ["Оценка заказчиков", (m: ModeStats) => (m.avg_rating ? `${m.avg_rating} из 5 (${m.reviews})` : "—")],
                  ] as [string, (m: ModeStats) => string][]
                ).map(([label, value]) => (
                  <tr key={label}>
                    <td>{label}</td>
                    {kpi.modes!.map((m) => (
                      <td key={m.mode} className="nowrap">
                        {value(m)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <section className="card">
        <h2>Фотоотчёты по объектам</h2>
        {kpi.objects.length === 0 ? (
          <p className="muted">Объектов в пилоте пока нет. Объект попадает сюда после резерва денег на первый этап.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Объект</th>
                  <th>Подрядчик</th>
                  <th>Дней с отчётом</th>
                  <th>Последний отчёт</th>
                </tr>
              </thead>
              <tbody>
                {kpi.objects.map((o) => {
                  const pct = o.working_days ? Math.round((100 * o.days_with_reports) / o.working_days) : 0;
                  return (
                    <tr key={o.object_id}>
                      <td>
                        <Link href={`/objects/${o.object_id}`}>{o.address}</Link>
                        <div className="muted small">{OBJECT_STATUS_LABELS[o.status] ?? o.status}</div>
                      </td>
                      <td>{o.contractor ?? "—"}</td>
                      <td className={o.working_days && pct < 85 ? "error-text nowrap" : "nowrap"}>
                        {o.days_with_reports} из {o.working_days} ({pct} %)
                      </td>
                      <td className="nowrap">{o.last_report_at ? formatDate(o.last_report_at) : "нет"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
