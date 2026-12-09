"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";

import { api, errorText } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { qty, rub } from "@/lib/format";

import { ErrorNote, Loading, Shell } from "../../../components";
import { BrigadePicker, HandoffPanel, type HandoffResult } from "../../../design-flow";
import { ApprovalBar, MaterialDialog, SlotList, allSlots, isApproved, type SlotRef } from "../../../material-card";
import { DesignerChat } from "../../../designer-chat";
import { DesignQuotaCard, DesignRevisionsCard } from "../../../design-quota";
import { MoveinDesignLink } from "../../../movein";
import { DesignTabs, DesignViewer, Step, useDesignTab, useOpenSteps } from "../../../design-view";
import { SecurityPanel } from "../../../security";
import { RoomDecor, SoulPanel, type Decor, type Soul } from "../../../soul";
import {
  RoomPreview,
  mainRenders,
  roughRub,
  type DesignEstimate,
  type DesignInfo,
  type DesignLine,
  type DesignMaterial,
  type DesignProject,
  type DesignRoom,
} from "../../../design";

/** В «Ремонте с душой» утверждённый дизайн открывается только через доработку у дизайнера. */
function locked(p: DesignProject | null): DesignProject | null {
  return p && p.soul && p.finalized_at ? { ...p, can_edit: false } : p;
}

/** Умный дизайн-проект: стиль → план БТИ → отделка по комнатам → стоимость → картинки и ролик. */
export default function DesignPage() {
  const { id } = useParams<{ id: string }>();
  const { me, loading } = useRequireAuth();
  const [info, setInfo] = useState<DesignInfo | null>(null);
  const [catalog, setCatalog] = useState<DesignMaterial[]>([]);
  const [project, setProject] = useState<DesignProject | null | undefined>(undefined);
  const [estimate, setEstimate] = useState<DesignEstimate | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [handoffNotes, setHandoffNotes] = useState<string[]>([]);

  const [decor, setDecor] = useState<Decor[]>([]);
  const [soul, setSoul] = useState<Soul | null>(null);
  const [tab, setTab] = useDesignTab();
  const steps = useOpenSteps(id, currentSteps(project ?? null));
  const materials = useMemo(() => {
    const m = new Map<string, DesignMaterial>();
    for (const x of [...catalog, ...(project?.materials ?? [])]) m.set(x.id, x);
    return m;
  }, [catalog, project?.materials]);

  const apply = useCallback(
    async (p: DesignProject | null) => {
      setProject(locked(p));
      setEstimate(p ? await api<DesignEstimate>(`/objects/${id}/design/estimate`) : null);
      if (p) {
        const [d, s] = await Promise.all([api<Decor[]>(`/objects/${id}/design/decor`), api<Soul>(`/objects/${id}/soul`)]);
        setDecor(d);
        setSoul(s);
      }
    },
    [id],
  );

  const load = useCallback(async () => {
    try {
      const [i, mats, p] = await Promise.all([
        api<DesignInfo>("/design/info"),
        api<DesignMaterial[]>("/design/materials"),
        api<DesignProject | null>(`/objects/${id}/design`),
      ]);
      setInfo(i);
      setCatalog(mats);
      await apply(p);
    } catch (err) {
      setError(errorText(err));
    }
  }, [id, apply]);
  useEffect(() => {
    if (me) void load();
  }, [me, load]);

  // Пока рисуются картинки или готовится ролик — тихо обновляем.
  const waiting =
    !!project &&
    (project.renders.some((r) => r.status === "queued" || r.status === "running") || project.video_status === "processing");
  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(async () => {
      try {
        setProject(locked(await api<DesignProject | null>(`/objects/${id}/design`)));
      } catch {
        /* следующая попытка */
      }
    }, 8000);
    return () => clearInterval(t);
  }, [waiting, id]);

  async function run(fn: () => Promise<DesignProject>) {
    setBusy(true);
    setError(null);
    try {
      await apply(await fn());
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading || !me) return <Shell><Loading /></Shell>;
  if (project === undefined || !info) return <Shell>{error ? <ErrorNote text={error} /> : <Loading />}</Shell>;

  const canEdit = project ? project.can_edit : true;
  const pictures = project ? project.renders.filter((r) => r.url).length : 0;
  const styleTitle = info.styles.find((s) => s.key === project?.style)?.title;
  const totalArea = project ? project.rooms.reduce((s, r) => s + (Number(r.area) || 0), 0) : 0;
  const slotRefs = project ? allSlots(project, info) : [];
  const slotsTotal = slotRefs.length;
  const approvedNow = project ? slotRefs.filter((r) => isApproved(project, r)).length : 0;
  const drawRoom = (roomKey: string, view = "main") =>
    run(() => api<DesignProject>(`/objects/${id}/design/renders`, { method: "POST", body: { room_key: roomKey, view } }));
  const orderVideo = () => run(() => api<DesignProject>(`/objects/${id}/design/video`, { method: "POST" }));

  function editRoom(roomKey: string) {
    setTab("project");
    steps.show("rooms");
    setTimeout(() => document.getElementById(`room-${roomKey}`)?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
  }

  return (
    <Shell wide>
      <p>
        <Link href={`/objects/${id}`}>← К объекту</Link>
      </p>
      <h1>Дизайн-проект</h1>
      <ErrorNote text={error} />
      <DesignQuotaCard
        objectId={id}
        refresh={`${project?.version ?? 0}:${project?.renders.length ?? 0}:${project?.renders.filter((r) => r.status === "done").length ?? 0}:${project?.video_status ?? ""}`}
      />
      {project && !project.soul && (
        <DesignRevisionsCard
          objectId={id}
          rooms={project.rooms.map((r) => ({ key: r.key, name: r.name }))}
          style={project.style}
          styleTitle={styleTitle ?? ""}
          drawing={project.renders.some((r) => r.status === "queued" || r.status === "running")}
          canEdit={project.can_edit}
          refresh={`${project.version}:${project.renders.filter((r) => r.status === "done").length}:${project.renders.length}`}
          onChanged={() => void load()}
        />
      )}
      <DesignerChat objectId={id} refresh={`${project?.updated_at ?? ""}:${project?.pricing_org_id ?? ""}`} />
      {project && <DesignTabs tab={tab} onTab={setTab} pictures={pictures} />}
      {project && tab === "view" ? (
        <DesignViewer
          info={info}
          project={project}
          materials={materials}
          busy={busy}
          onDraw={drawRoom}
          onDrawAll={() => run(() => api<DesignProject>(`/objects/${id}/design/renders`, { method: "POST", body: {} }))}
          onVideo={orderVideo}
          onEdit={editRoom}
        />
      ) : (
        <>
          {project && (
            <p className="steps-tools">
              <button type="button" className="link" onClick={() => steps.setAll(ALL_STEPS)}>
                Развернуть все шаги
              </button>
              <button type="button" className="link" onClick={() => steps.setAll([])}>
                Свернуть все
              </button>
            </p>
          )}
          <Step
            num={1}
            id="step-style"
            title="Стиль"
            done={!!project}
            summary={styleTitle}
            open={!project || steps.isOpen("style")}
            onToggle={() => project && steps.toggle("style")}
          >
            <StylePicker
              info={info}
              current={project?.style ?? null}
              disabled={busy || !canEdit}
              onPick={(style, roomsCount) =>
                run(() => api<DesignProject>(`/objects/${id}/design`, { method: "PUT", body: { style, rooms_count: roomsCount } }))
              }
              isNew={!project}
            />
          </Step>
          {project && (
            <>
              <SoulPanel
                objectId={id}
                styles={Object.fromEntries(info.styles.map((s) => [s.key, s.title]))}
                rooms={project.rooms.map((r) => ({ key: r.key, name: r.name }))}
                onChanged={load}
              />
              <Step
                num={2}
                id="step-plan"
                title="План и помещения"
                done={!!project.plan_url}
                summary={`${project.rooms.length} ${plural(project.rooms.length, "помещение", "помещения", "помещений")} · ${qty(totalArea.toFixed(1))} м²${project.plan_url ? " · план загружен" : ""}`}
                open={steps.isOpen("plan")}
                onToggle={() => steps.toggle("plan")}
              >
                <PlanAndRooms
                  info={info}
                  project={project}
                  busy={busy}
                  onUpload={(file) => {
                    const form = new FormData();
                    form.append("plan", file);
                    return run(() => api<DesignProject>(`/objects/${id}/design/plan`, { method: "POST", form }));
                  }}
                  onSave={(rooms) =>
                    run(() => api<DesignProject>(`/objects/${id}/design/rooms`, { method: "PUT", body: { rooms } }))
                  }
                />
              </Step>
              <Step
                num={3}
                id="step-rooms"
                title="Отделка по комнатам"
                summary={`${project.rooms.length} ${plural(project.rooms.length, "комната", "комнаты", "комнат")}${info.pick.approval ? ` · утверждено ${approvedNow} из ${slotsTotal}` : ""}${pictures ? ` · ${pictures} ${plural(pictures, "картинка", "картинки", "картинок")}` : ""}`}
                open={steps.isOpen("rooms")}
                onToggle={() => steps.toggle("rooms")}
              >
                <Rooms
                  info={info}
                  project={project}
                  catalog={catalog}
                  busy={busy}
                  decor={decor}
                  roomNotes={soul?.contract?.room_notes ?? {}}
                  onDecor={setDecor}
                  canDraw={!!info.renderer}
                  onDraw={drawRoom}
                  estimate={estimate}
                  onChoose={(room, slot, materialId, approve) =>
                    run(() =>
                      api<DesignProject>(`/objects/${id}/design/rooms/${room}/${slot}`, {
                        method: "PUT",
                        body: { material_id: materialId, approve },
                      }),
                    )
                  }
                  onApprove={(room, slot, approved) =>
                    run(() =>
                      api<DesignProject>(`/objects/${id}/design/approve`, {
                        method: "PUT",
                        body: { room_key: room, slot, approved },
                      }),
                    )
                  }
                  onDoor={(room, opts) =>
                    run(() => api<DesignProject>(`/objects/${id}/design/doors/${room}`, { method: "PUT", body: opts }))
                  }
                />
                {pictures > 0 && (
                  <p>
                    <button type="button" className="secondary" onClick={() => setTab("view")}>
                      Смотреть картинки крупно
                    </button>
                  </p>
                )}
              </Step>
              <Step
                num={4}
                id="step-security"
                title="Безопасность дома"
                done={(project.security ?? []).length > 0}
                summary={securitySummary(project)}
                open={steps.isOpen("security")}
                onToggle={() => steps.toggle("security")}
              >
                <SecurityPanel
                  project={project}
                  busy={busy}
                  onSave={(systems) =>
                    run(() => api<DesignProject>(`/objects/${id}/design/security`, { method: "PUT", body: { systems } }))
                  }
                />
              </Step>
              {estimate && (
                <Step
                  num={5}
                  id="step-cost"
                  title="Сколько это будет стоить"
                  summary={`${roughRub(estimate.low_kop)} – ${roughRub(estimate.high_kop)}${project.pricing_org_name ? ` · ${project.pricing_org_name}` : ""}`}
                  open={steps.isOpen("cost")}
                  onToggle={() => steps.toggle("cost")}
                >
                  <EstimateView estimate={estimate}>
                    <BrigadePicker
                      objectId={id}
                      project={project}
                      estimate={estimate}
                      busy={busy}
                      onPick={(orgId) =>
                        run(() => api<DesignProject>(`/objects/${id}/design/pricing`, { method: "PUT", body: { org_id: orgId } }))
                      }
                    />
                  </EstimateView>
                </Step>
              )}
              <section className="card step-link">
                <button type="button" className="step-head" onClick={() => setTab("view")}>
                  <span className="step-num" aria-hidden="true">
                    6
                  </span>
                  <span className="step-title">
                    <b>Картинки и ролик</b>
                    <span className="muted small step-summary">
                      {pictures
                        ? `${pictures} из ${project.rooms.length} комнат нарисовано · открыть просмотр`
                        : "Открыть просмотр"}
                    </span>
                  </span>
                  <span className="step-chevron right" aria-hidden="true" />
                </button>
              </section>
              {estimate && (
                <Step
                  num={7}
                  id="step-handoff"
                  title="Смета и материалы"
                  done={!!project.handoff?.order_id}
                  summary={handoffSummary(project)}
                  open={steps.isOpen("handoff")}
                  onToggle={() => steps.toggle("handoff")}
                >
                  <HandoffPanel
                    objectId={id}
                    project={project}
                    estimate={estimate}
                    busy={busy}
                    notes={handoffNotes}
                    onRun={() =>
                      run(async () => {
                        const res = await api<HandoffResult>(`/objects/${id}/design/handoff`, { method: "POST", body: {} });
                        setHandoffNotes(res.notes);
                        return res.project;
                      })
                    }
                  />
                </Step>
              )}
              <MoveinDesignLink objectId={id} num={estimate ? 8 : 7} />
            </>
          )}
        </>
      )}
    </Shell>
  );
}

const ALL_STEPS = ["style", "plan", "rooms", "security", "cost", "handoff"];

/** Какой шаг открыть, пока клиент сам ничего не сворачивал: тот, на котором он сейчас. */
function currentSteps(p: DesignProject | null): string[] {
  if (!p) return ["style"];
  if (p.handoff?.estimate_id) return ["handoff"];
  return ["rooms"];
}

function plural(n: number, one: string, few: string, many: string) {
  const d = n % 10;
  const dd = n % 100;
  if (d === 1 && dd !== 11) return one;
  if (d >= 2 && d <= 4 && (dd < 12 || dd > 14)) return few;
  return many;
}

function securitySummary(p: DesignProject): string {
  const offer = p.security_offer ?? [];
  const chosen = offer.filter((o) => (p.security ?? []).includes(o.key));
  if (!chosen.length) return "Сигнализация, камеры, датчики протечки и дыма, умный замок — добавить в ремонт";
  return `${chosen.map((o) => o.title).join(", ")} · ${roughRub(chosen.reduce((s, o) => s + o.total_kop, 0))}`;
}

function handoffSummary(p: DesignProject): string {
  const h = p.handoff;
  if (!h?.estimate_id) return "Собрать смету и корзину материалов";
  if (h.order_id) return "Заказ материалов оформлен";
  if (h.estimate_status === "approved") return "Смета утверждена";
  return h.stale ? "Смета собрана, дизайн с тех пор менялся" : "Смета собрана";
}

function StylePicker({
  info,
  current,
  disabled,
  isNew,
  onPick,
}: {
  info: DesignInfo;
  current: string | null;
  disabled: boolean;
  isNew: boolean;
  onPick: (style: string, roomsCount: number) => void;
}) {
  const [rooms, setRooms] = useState(2);
  return (
    <section className="card">
      <h2>1. Стиль</h2>
      {isNew && (
        <label className="field-title">
          Сколько жилых комнат
          <select value={rooms} onChange={(e) => setRooms(Number(e.target.value))}>
            {[1, 2, 3, 4].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="style-grid" role="radiogroup" aria-label="Стиль интерьера">
        {info.styles.map((s) => (
          <button
            key={s.key}
            type="button"
            role="radio"
            aria-checked={current === s.key}
            className="style-card"
            disabled={disabled}
            onClick={() => onPick(s.key, rooms)}
          >
            <span className="palette" aria-hidden="true">
              {s.palette.map((c) => (
                <span key={c} style={{ background: c }} />
              ))}
            </span>
            <b>{s.title}</b>
            <span className="muted small">{s.about}</span>
          </button>
        ))}
      </div>
      {current && <p className="muted small">Сменить стиль можно в любой момент — то, что вы выбрали сами, останется.</p>}
    </section>
  );
}

function PlanAndRooms({
  info,
  project,
  busy,
  onUpload,
  onSave,
}: {
  info: DesignInfo;
  project: DesignProject;
  busy: boolean;
  onUpload: (file: File) => Promise<void>;
  onSave: (rooms: DesignRoom[]) => Promise<void>;
}) {
  const [rooms, setRooms] = useState<DesignRoom[]>(project.rooms);
  useEffect(() => setRooms(project.rooms), [project.rooms]);
  const dirty = JSON.stringify(rooms) !== JSON.stringify(project.rooms);
  const total = rooms.reduce((s, r) => s + (Number(r.area) || 0), 0);

  function set(i: number, patch: Partial<DesignRoom>) {
    setRooms((rs) => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  }
  function add() {
    let n = rooms.length + 1;
    while (rooms.some((r) => r.key === `x${n}`)) n++;
    setRooms([...rooms, { key: `x${n}`, name: "Комната", type: "bedroom", area: 10, height: 2.7, perimeter: null, doors: 1, windows: 1 }]);
  }
  function save(e: FormEvent) {
    e.preventDefault();
    void onSave(rooms.map((r) => ({ ...r, area: Number(r.area), height: Number(r.height) })));
  }

  const [dragOver, setDragOver] = useState(false);
  const [fileName, setFileName] = useState<string | null>(null);
  const [badFile, setBadFile] = useState<string | null>(null);
  const isPdf = project.plan_type === "application/pdf";
  const recognized = info.plan_reader && !!project.plan_text;

  function pick(f: File | undefined | null) {
    if (!f) return;
    if (!/^(application\/pdf|image\/(jpeg|png))$/.test(f.type)) {
      setBadFile("Подойдёт PDF, JPEG или PNG. Если план на бумаге — сфотографируйте его.");
      return;
    }
    if (f.size > 10 * 1024 * 1024) {
      setBadFile("Файл больше 10 МБ. Сожмите его или сфотографируйте план телефоном.");
      return;
    }
    setBadFile(null);
    setFileName(f.name);
    void onUpload(f);
  }
  const fileInput = (capture: boolean) => (
    <input
      type="file"
      className="sr-only"
      accept={capture ? "image/*" : "application/pdf,image/jpeg,image/png"}
      capture={capture ? "environment" : undefined}
      disabled={busy}
      onChange={(e) => {
        pick(e.target.files?.[0]);
        e.target.value = "";
      }}
    />
  );

  return (
    <section className="card">
      <h2>2. План и помещения</h2>
      <p className="field-title">План БТИ</p>
      {project.plan_url ? (
        <div className="plan-file">
          <a className="plan-thumb" href={project.plan_url} target="_blank" rel="noreferrer" aria-label="Открыть план">
            {project.plan_type && !isPdf ? <img src={project.plan_url} alt="" /> : <span className="plan-thumb-pdf">PDF</span>}
          </a>
          <div className="plan-file-text">
            <strong>{fileName ?? "План загружен"}</strong>
            <span className="muted small">
              {busy
                ? "Загружаем…"
                : recognized
                  ? "Помещения и площади прочитаны с плана. Проверьте их ниже."
                  : "Сверьте помещения ниже с планом и поправьте площади, если отличаются."}
            </span>
            <span className="plan-file-actions small">
              <a href={project.plan_url} target="_blank" rel="noreferrer">
                Открыть
              </a>
              {project.can_edit && (
                <label className="link-like">
                  Заменить
                  {fileInput(false)}
                </label>
              )}
            </span>
          </div>
        </div>
      ) : project.can_edit ? (
        <div
          className={`plan-drop${dragOver ? " over" : ""}${busy ? " busy" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            pick(e.dataTransfer.files?.[0]);
          }}
        >
          <span className="plan-drop-icon" aria-hidden="true" />
          <div className="plan-drop-text">
            <strong>{busy ? "Загружаем план…" : "Загрузите план квартиры"}</strong>
            <span className="muted small">
              {info.plan_reader
                ? "Помещения и площади прочитаем с экспликации сами."
                : "Он пригодится дизайнеру, замерщику и бригаде."}{" "}
              PDF, JPEG или PNG до 10 МБ.
            </span>
          </div>
          <div className="plan-drop-actions">
            <label className={`button-like${busy ? " disabled" : ""}`}>
              Выбрать файл
              {fileInput(false)}
            </label>
            <label className={`button-like secondary only-touch${busy ? " disabled" : ""}`}>
              Сфотографировать
              {fileInput(true)}
            </label>
            <span className="muted small only-mouse">или перетащите файл сюда</span>
          </div>
        </div>
      ) : (
        <p className="muted small">План ещё не загружен.</p>
      )}
      {badFile && (
        <p className="error small" role="alert">
          {badFile}
        </p>
      )}

      <p className="field-title">Помещения</p>
      {!project.plan_url && (
        <p className="muted small">
          Мы заранее расписали помещения по общей площади квартиры. Сверьте их с планом БТИ: поправьте площади, добавьте или уберите
          комнаты.
        </p>
      )}
      <form onSubmit={save}>
        <div className="rooms-grid" role="table" aria-label="Помещения">
          <div className="rooms-row rooms-head" role="row">
            <span role="columnheader">Название</span>
            <span role="columnheader">Тип</span>
            <span role="columnheader">Площадь, м²</span>
            <span role="columnheader">Высота, м</span>
            <span role="columnheader">Окна</span>
            {project.can_edit && <span role="columnheader" aria-label="Убрать" />}
          </div>
          {rooms.map((r, i) => (
            <div className="rooms-row" role="row" key={r.key}>
              <label className="rc-name" role="cell">
                <span className="rc-label">Название</span>
                <input value={r.name} disabled={!project.can_edit} onChange={(e) => set(i, { name: e.target.value })} />
              </label>
              <label className="rc-type" role="cell">
                <span className="rc-label">Тип</span>
                <select value={r.type} disabled={!project.can_edit} onChange={(e) => set(i, { type: e.target.value })}>
                  {Object.entries(info.room_types).map(([k, t]) => (
                    <option key={k} value={k}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
              <label className="rc-num" role="cell">
                <span className="rc-label">Площадь, м²</span>
                <input
                  inputMode="decimal"
                  value={String(r.area)}
                  disabled={!project.can_edit}
                  onChange={(e) => set(i, { area: e.target.value.replace(",", ".") as unknown as number })}
                />
              </label>
              <label className="rc-num" role="cell">
                <span className="rc-label">Высота, м</span>
                <input
                  inputMode="decimal"
                  value={String(r.height)}
                  disabled={!project.can_edit}
                  onChange={(e) => set(i, { height: e.target.value.replace(",", ".") as unknown as number })}
                />
              </label>
              <label className="rc-num" role="cell">
                <span className="rc-label">Окна</span>
                <input
                  type="number"
                  min={0}
                  max={10}
                  value={r.windows}
                  disabled={!project.can_edit}
                  onChange={(e) => set(i, { windows: Number(e.target.value) })}
                />
              </label>
              {project.can_edit && (
                <span className="rc-del" role="cell">
                  <button
                    type="button"
                    className="link"
                    title="Убрать помещение"
                    aria-label={`Убрать «${r.name}»`}
                    disabled={rooms.length < 2}
                    onClick={() => setRooms(rooms.filter((_, j) => j !== i))}
                  >
                    Убрать
                  </button>
                </span>
              )}
            </div>
          ))}
        </div>
        <p className="rooms-total">
          Всего <strong>{qty(total.toFixed(1))} м²</strong> · {rooms.length} {plural(rooms.length, "помещение", "помещения", "помещений")}
        </p>
        {project.can_edit && (
          <div className="row">
            <button type="button" className="secondary" onClick={add}>
              Добавить помещение
            </button>
            <button type="submit" className="primary" disabled={busy || !dirty}>
              {dirty ? "Сохранить помещения" : "Сохранено"}
            </button>
          </div>
        )}
      </form>
    </section>
  );
}

function Rooms({
  info,
  project,
  catalog,
  busy,
  estimate,
  onChoose,
  onApprove,
  onDoor,
  decor,
  roomNotes,
  onDecor,
  canDraw,
  onDraw,
}: {
  info: DesignInfo;
  project: DesignProject;
  catalog: DesignMaterial[];
  busy: boolean;
  estimate: DesignEstimate | null;
  onChoose: (room: string, slot: string, materialId: string | null, approve: boolean) => Promise<void>;
  onApprove: (room: string | null, slot: string | null, approved: boolean) => Promise<void>;
  onDoor: (room: string, opts: { width: number; side: string | null; extension: boolean }) => Promise<void>;
  decor: Decor[];
  roomNotes: Record<string, string>;
  onDecor: (next: Decor[]) => void;
  canDraw: boolean;
  onDraw: (roomKey: string) => void;
}) {
  const byId = useMemo(() => {
    const m = new Map<string, DesignMaterial>();
    for (const x of [...catalog, ...project.materials]) m.set(x.id, x);
    return m;
  }, [catalog, project.materials]);
  const main = mainRenders(project);
  const renders = new Map(main.filter((r) => r.url).map((r) => [r.room_key, r.url as string]));
  const drawing = new Set(
    main.filter((r) => r.status === "queued" || r.status === "running").map((r) => r.room_key),
  );
  const stale = new Set(main.filter((r) => r.stale).map((r) => r.room_key));
  const failed = new Map(main.filter((r) => r.status === "failed").map((r) => [r.room_key, r.error]));
  const [at, setAt] = useState<SlotRef | null>(null);

  return (
    <section className="card">
      <h2>3. Отделка по комнатам</h2>
      {info.pick.approval && (
        <ApprovalBar project={project} info={info} busy={busy} onApproveAll={() => void onApprove(null, null, true)} />
      )}
      <p className="muted small">
        {info.stores.length > 0
          ? `Всё подобрано из каталогов магазинов (${info.stores.join(", ")}) по текущим ценам — эти же материалы привезёт закупка.`
          : "Всё подобрано из нашего каталога — эти же материалы привезёт закупка."}{" "}
        Нажмите на позицию: откроется карточка товара с фото, артикулом, ценой и характеристиками, а под ней — все
        подходящие варианты. Меняйте по вкусу{info.pick.approval ? " и утверждайте" : ""}: картинка и стоимость
        пересчитаются сразу.
      </p>
      <div className="design-rooms">
        {project.rooms.map((room) => {
          const sel = project.selections[room.key] ?? {};
          const pick = (slot: string) => (sel[slot] ? byId.get(sel[slot]) : undefined);
          const render = renders.get(room.key);
          return (
            <article key={room.key} id={`room-${room.key}`} className="boxed design-room">
              <h3>
                {room.name} <span className="muted small">{qty(room.area)} м²</span>
              </h3>
              {render ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img className="room-render" src={render} alt={`Как может выглядеть: ${room.name}`} loading="lazy" />
              ) : (
                <RoomPreview room={room} pick={pick} />
              )}
              {render && stale.has(room.key) && (
                <p className="muted small">Картинка нарисована до ваших последних правок.</p>
              )}
              {failed.has(room.key) && !drawing.has(room.key) && (
                <p className="error small">Картинка не получилась{failed.get(room.key) ? `: ${failed.get(room.key)}` : ""}</p>
              )}
              {canDraw && project.can_edit && (!render || stale.has(room.key)) && (
                <p className="small">
                  {drawing.has(room.key) ? (
                    <span className="muted">Рисуем картинку, обычно 1–2 минуты…</span>
                  ) : (
                    <button type="button" className="secondary small" disabled={busy} onClick={() => onDraw(room.key)}>
                      {render ? "Нарисовать заново" : "Нарисовать эту комнату"}
                    </button>
                  )}
                </p>
              )}
              <SlotList
                room={room}
                info={info}
                project={project}
                byId={byId}
                busy={busy}
                onOpen={setAt}
                onApprove={(roomKey, slot) => void onApprove(roomKey, slot, true)}
              />
              <RoomDecor
                objectId={project.object_id}
                roomKey={room.key}
                items={decor.filter((d) => d.room_key === room.key)}
                canEdit={project.can_edit}
                note={roomNotes[room.key]}
                onChanged={onDecor}
              />
            </article>
          );
        })}
      </div>
      <MaterialDialog
        at={at}
        info={info}
        project={project}
        catalog={catalog}
        byId={byId}
        estimate={estimate}
        busy={busy}
        onClose={() => setAt(null)}
        onNavigate={setAt}
        onChoose={(ref, materialId, approve) => onChoose(ref.room, ref.slot, materialId, approve)}
        onApprove={(ref, approved) => onApprove(ref.room, ref.slot, approved)}
        onDoor={onDoor}
      />
    </section>
  );
}

const SOURCE: Record<string, string> = { brigade: "цена бригады", platform: "средняя цена", default: "ориентир" };

function EstimateView({ estimate, children }: { estimate: DesignEstimate; children?: ReactNode }) {
  const [open, setOpen] = useState(false);
  const groups: [string, DesignLine[]][] = [
    ["Чистовые материалы", estimate.lines.filter((l) => l.kind === "material" && l.group === "finish")],
    ["Черновые материалы", estimate.lines.filter((l) => l.kind === "material" && l.group === "rough")],
    ["Системы безопасности", estimate.lines.filter((l) => l.group === "security")],
    ["Работы", estimate.lines.filter((l) => l.kind === "work" && l.group !== "security")],
  ];
  return (
    <section className="card">
      <h2>5. Сколько это будет стоить</h2>
      <p className="estimate-range">
        {roughRub(estimate.low_kop)} – {roughRub(estimate.high_kop)}
      </p>
      <p>
        Материалы: <b>{rub(estimate.materials_kop)}</b> · Работы: <b>{rub(estimate.works_kop)}</b>
        {estimate.security_kop ? (
          <>
            {" "}
            · В том числе безопасность: <b>{rub(estimate.security_kop)}</b>
          </>
        ) : null}
      </p>
      {estimate.warnings.map((w) => (
        <p key={w} className="note-warn small">
          {w}
        </p>
      ))}
      {children}
      <p className="muted small">
        Пол {qty(estimate.floor_area)} м², стены {qty(estimate.wall_area)} м². Это оценка по плану: после замера
        инженер уточнит объёмы, разброс обычно ±15 %.
      </p>
      <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? "Скрыть расчёт" : "Показать расчёт по позициям"}
      </button>
      {open &&
        groups.map(
          ([title, lines]) =>
            lines.length > 0 && (
              <div key={title}>
                <h3>{title}</h3>
                <ul className="list">
                  {lines.map((l, i) => (
                    <li key={i} className="row between">
                      <span>
                        {l.title}
                        {l.room && <span className="muted small"> · {l.room}</span>}
                        {l.store && <span className="muted small"> · {l.store}</span>}
                        {l.kind === "work" && SOURCE[l.price_source] && (
                          <span className="muted small"> · {SOURCE[l.price_source]}</span>
                        )}
                        <br />
                        <span className="muted small">
                          {qty(l.qty)} {l.unit}
                          {l.packs ? ` · ${l.packs} × ${l.pack_title ?? "упак."}` : ""} × {rub(l.unit_price_kop)}
                        </span>
                      </span>
                      <b>{rub(l.total_kop)}</b>
                    </li>
                  ))}
                </ul>
              </div>
            ),
        )}
    </section>
  );
}
