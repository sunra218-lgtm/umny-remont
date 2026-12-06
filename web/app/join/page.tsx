"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { KIND_LABELS } from "@/lib/format";
import type { ContractorKind } from "@/lib/types";

import { ErrorNote, Loading, Shell } from "../components";

type OrgOut = { id: string; legal_name: string };

const KINDS: ContractorKind[] = ["company", "brigade", "master", "architect", "engineer", "specialist"];

/** Самостоятельная регистрация строительной компании, бригады или мастера. */
export default function JoinPage() {
  const { me, loading, reload } = useAuth();
  const router = useRouter();
  const [kind, setKind] = useState<ContractorKind>("company");
  const [inn, setInn] = useState("");
  const [legal, setLegal] = useState("");
  const [name, setName] = useState("");
  const [city, setCity] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (loading || me) return;
    sessionStorage.setItem("after_login", "/join");
    router.replace("/login");
  }, [loading, me, router]);

  const own = me?.memberships.find((m) => m.org_type === "contractor" && m.role === "contractor_admin");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const org = await api<OrgOut>("/organizations/register-contractor", {
        method: "POST",
        body: { inn: inn.trim(), legal_name: legal.trim(), kind, display_name: name.trim() || null, city: city.trim() || null },
      });
      await reload();
      router.push(`/contractors/${org.id}`);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading || !me) return <Loading />;

  return (
    <Shell>
      <h1>Регистрация компании</h1>
      {own ? (
        <div className="boxed">
          <p>Вы уже руководитель подрядчика «{own.org_name}». Заполните витрину, цену за м² и прайс работ на странице компании.</p>
          <Link className="button primary" href={`/contractors/${own.org_id}`}>
            Открыть страницу компании
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="boxed">
          <p className="muted">
            После регистрации заполните витрину: виды работ, фото объектов, цену за м² и прайс работ. Мы проверим документы, и компания
            появится в каталоге маркетплейса и в сравнении бригад у заказчиков.
          </p>
          <label htmlFor="j-kind">Кто вы</label>
          <select id="j-kind" value={kind} onChange={(e) => setKind(e.target.value as ContractorKind)}>
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {KIND_LABELS[k]}
              </option>
            ))}
          </select>
          <label htmlFor="j-inn">ИНН (ООО, ИП или самозанятого)</label>
          <input id="j-inn" inputMode="numeric" maxLength={12} value={inn} onChange={(e) => setInn(e.target.value.replace(/\D/g, ""))} />
          <label htmlFor="j-legal">Название по документам</label>
          <input
            id="j-legal"
            maxLength={300}
            value={legal}
            placeholder="ООО «Ремонт Плюс» или ИП Иванов И. И."
            onChange={(e) => setLegal(e.target.value)}
          />
          <label htmlFor="j-name">Название для заказчиков, если другое</label>
          <input id="j-name" maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
          <label htmlFor="j-city">Город</label>
          <input id="j-city" maxLength={100} value={city} onChange={(e) => setCity(e.target.value)} />
          <ErrorNote text={error} />
          <button type="submit" className="primary" disabled={busy || ![10, 12].includes(inn.length) || legal.trim().length < 2}>
            Зарегистрировать компанию
          </button>
        </form>
      )}
    </Shell>
  );
}
