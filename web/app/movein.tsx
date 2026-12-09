"use client";

// «Заезжай и живи»: готовая к жизни квартира после ремонта — мебель, кухня, техника, свет,
// декор, постельное бельё и полотенца по комнатам. Сервер: backend/app/modules/movein.

import Link from "next/link";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { rub } from "@/lib/format";
import type { RepairObject } from "@/lib/types";

import { moduleOn } from "./modules";

export type MoveinItem = {
  id: string;
  category: string;
  title: string;
  qty: number;
  price_kop: number;
  total_kop: number;
  partner_id: string | null;
  partner: string | null;
  ad_label: string | null;
  has_link: boolean;
  image_url: string | null;
  source: "template" | "lux" | "manual";
  state: "proposed" | "approved" | "bought";
  visible: boolean;
};

export type MoveinRoom = {
  key: string;
  name: string;
  type: string;
  items: MoveinItem[];
  total_kop: number;
  render: { status: string; url: string | null; error: string | null } | null;
};

export type MoveinPartner = {
  id: string;
  name: string;
  categories: string[];
  perk: string | null;
  ad_label: string | null;
  site_url: string | null;
};

export type Movein = {
  enabled: boolean;
  offer: boolean;
  tier: "base" | "comfort" | "premium" | null;
  rooms: MoveinRoom[];
  total_kop: number;
  approved_kop: number;
  bought_kop: number;
  partners: MoveinPartner[];
  can_edit: boolean;
  can_manage: boolean;
  manager_order: boolean;
  order: { id: string; number: number; status: string; status_title: string } | null;
  renders_left: number | null;
  renderer_on: boolean;
  updated_at: string | null;
};

export type MoveinInfo = {
  enabled: boolean;
  offer_in_design: boolean;
  categories: Record<string, string>;
  tiers: Record<string, string>;
  tier_factors: Record<string, number>;
};

/** Сумма без копеек: «≈ 1 240 000 ₽». */
export function roundRub(kop: number): string {
  return rub(Math.round(kop / 100_00) * 100_00).replace(/,00/, "");
}

/** Блок на странице объекта. После приёмки последнего этапа — заметное предложение. */
export function MoveinEntry({ obj, place }: { obj: RepairObject; place: "top" | "side" }) {
  const [state, setState] = useState<Movein | null>(null);

  useEffect(() => {
    if (!moduleOn(obj, "movein") || !(obj.access.is_customer || obj.access.is_admin)) return;
    api<Movein>(`/objects/${obj.id}/movein`).then(setState, () => setState(null));
  }, [obj]);

  if (!state || !state.enabled) return null;
  // Предложение после приёмки — над страницей объекта, обычный блок — в боковой колонке.
  if ((place === "top") !== state.offer) return null;
  const href = `/objects/${obj.id}/movein`;
  if (state.offer) {
    return (
      <section className="card movein-offer" id="movein">
        <h2>Ремонт принят. Заезжайте и живите</h2>
        <p>
          Мы собрали для вашей квартиры всё, что нужно для жизни: мебель, кухню, технику, свет, шторы, постельное бельё и полотенца. По
          комнатам, со сметой и ссылками на проверенные магазины.
        </p>
        <p>
          Комплект на {roundRub(state.total_kop)}. Можно убрать лишнее, заменить или передать всё менеджеру: он закажет и привезёт.
        </p>
        <Link className="button primary" href={href}>
          Посмотреть комплект
        </Link>
      </section>
    );
  }
  return (
    <section className="card" id="movein">
      <h2>Заезжай и живи</h2>
      {state.rooms.length ? (
        <p>
          Комплект квартиры: {state.rooms.length} комн., {roundRub(state.total_kop)}
          {state.order && <> · у менеджера, заказ №{state.order.number}: {state.order.status_title.toLowerCase()}</>}
        </p>
      ) : (
        <p className="muted">
          Мебель, кухня, техника, бельё и полотенца по вашим комнатам — чтобы после ремонта сразу заехать. Соберём комплект со сметой за
          минуту.
        </p>
      )}
      <Link className="button secondary small" href={href}>
        {state.rooms.length ? "Открыть комплект" : "Собрать комплект"}
      </Link>
    </section>
  );
}

/** Шаг дизайн-проекта: обставить квартиру можно продумать ещё до ремонта. */
export function MoveinDesignLink({ objectId, num }: { objectId: string; num: number }) {
  const [kit, setKit] = useState<Movein | null>(null);
  useEffect(() => {
    Promise.all([api<MoveinInfo>("/movein/info"), api<Movein>(`/objects/${objectId}/movein`)]).then(
      ([i, k]) => setKit(i.offer_in_design && k.enabled && k.can_edit ? k : null),
      () => setKit(null),
    );
  }, [objectId]);
  if (!kit) return null;
  return (
    <section className="card step-link">
      <Link className="step-head" href={`/objects/${objectId}/movein`}>
        <span className="step-num" aria-hidden="true">
          {num}
        </span>
        <span className="step-title">
          <b>Заезжай и живи: мебель и текстиль</b>
          <span className="muted small step-summary">
            {kit.rooms.length
              ? `Комплект квартиры: ${roundRub(kit.total_kop)} · открыть`
              : "Комнаты с мебелью и декором, комплект до постельного белья и полотенец со сметой"}
          </span>
        </span>
        <span className="step-chevron right" aria-hidden="true" />
      </Link>
    </section>
  );
}
