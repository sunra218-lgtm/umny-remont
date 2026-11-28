import type { Metadata } from "next";

import { investor, mln, rub, site } from "@/data/site";

import { Icon } from "../_ui/icons";
import { CashChart, FeatureTabs, SlideDots } from "../_ui/investor-parts";
import { LeadForm } from "../_ui/lead-form";

export const metadata: Metadata = {
  title: `Инвесторам — ${site.brand}`,
  description: "Платформа безопасного ремонта: деньги в резерве банка до приёмки этапа. MVP готов, раунд 20 млн ₽ тремя траншами под контрольные точки.",
  robots: { index: false },
};

const SLIDES = [
  { id: "s-title", title: "Титул" },
  { id: "s-problem", title: "Проблема" },
  { id: "s-solution", title: "Решение" },
  { id: "s-product", title: "Продукт" },
  { id: "s-market", title: "Рынок" },
  { id: "s-competitors", title: "Конкуренты" },
  { id: "s-model", title: "Бизнес-модель" },
  { id: "s-plan", title: "Финплан" },
  { id: "s-round", title: "Раунд" },
  { id: "s-status", title: "Готовность" },
  { id: "s-team", title: "Команда" },
  { id: "s-risks", title: "Риски" },
  { id: "s-contact", title: "Контакт" },
];

function Num({ n }: { n: number }) {
  return (
    <span className="slide-num">
      {String(n).padStart(2, "0")} / {String(SLIDES.length).padStart(2, "0")}
    </span>
  );
}

export default function InvestorsPage() {
  const unitRevenue = investor.unit.reduce((s, x) => s + x.value, 0);
  return (
    <>
      <SlideDots ids={SLIDES} />

      <section className="slide hero" id="s-title" style={{ borderTop: 0 }}>
        <div className="grid-bg" />
        <div className="wrap" style={{ position: "relative" }}>
          <span className="live">
            <span className="dot" /> Инвестиционная презентация · 2026
          </span>
          <h1 style={{ maxWidth: 980 }}>
            {site.brand}: <span className="gold">ремонт, где деньги отдаются только за принятую работу</span>
          </h1>
          <p className="sub" style={{ maxWidth: 760 }}>
            Платформа ремонта под ключ для новостроек Москвы и МО. Резерв денег в банке с выплатой по актам этапов, ежедневный фотоконтроль,
            технадзор скрытых работ и закупка материалов к старту каждого этапа.
          </p>
          <div className="cards" style={{ marginTop: 48 }}>
            <div className="stat">
              <b>{mln(investor.round)}</b>
              <p>раунд, три транша под контрольные точки</p>
            </div>
            <div className="stat">
              <b>MVP готов</b>
              <p>код написан основателями, тестовый стенд работает</p>
            </div>
            <div className="stat">
              <b>{rub(unitRevenue)}</b>
              <p>доход платформы с объекта 60 м² (модель)</p>
            </div>
          </div>
        </div>
      </section>

      <section className="slide light" id="s-problem">
        <div className="wrap">
          <Num n={2} />
          <h2 style={{ marginTop: 16, maxWidth: 900 }}>Рынок ремонта живёт на авансах и доверии на слово</h2>
          <div className="cards" style={{ marginTop: 40 }}>
            {[
              ["Деньги вперёд", "Заказчик платит аванс до работ и теряет рычаг, если бригада подвела."],
              ["Смета растёт", "Допработы появляются по ходу, а итоговый бюджет становится сюрпризом."],
              ["Скрытые работы", "Проводку и трубы закрывают без проверки — дефекты всплывают через годы."],
              ["Сделка уходит", "Маркетплейсы услуг теряют клиента после знакомства: деньги идут мимо платформы."],
            ].map(([t, x]) => (
              <div className="pain" key={t}>
                <h3>{t}</h3>
                <p>{x}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="slide" id="s-solution">
        <div className="wrap">
          <Num n={3} />
          <h2 style={{ marginTop: 16, maxWidth: 900 }}>Решение: деньги, качество и сроки под контролем платформы</h2>
          <div className="cards" style={{ marginTop: 40 }}>
            {[
              ["wallet", "Резерв в банке", "Заказчик резервирует этап. Подрядчик получает деньги по подписанному акту, спор замораживает выплату."],
              ["camera", "Фотоконтроль и технадзор", "Фото по чек-листу каждый день с защитой от подделки, стоп-точки скрытых работ, камеры с таймлапсом."],
              ["box", "Закупки к этапу", "Корзина из сметы и техкарт, оплата поставщику после приёмки доставки. Это и маржа платформы."],
            ].map(([i, t, x]) => (
              <div className="card" key={t}>
                <span className="icon">
                  <Icon name={i} />
                </span>
                <h3>{t}</h3>
                <p>{x}</p>
              </div>
            ))}
          </div>
          <div className="flow" style={{ marginTop: 24 }}>
            {[
              ["Заказчик", "утверждает смету"],
              ["Банк", "держит резерв этапа"],
              ["Бригада", "работает по техкарте"],
              ["Эксперт", "принимает этап"],
              ["Акт", "подписан кодом из СМС"],
              ["Выплата", "подрядчику и поставщику"],
            ].map(([t, x], i) => (
              <div key={t}>
                <b>{String(i + 1).padStart(2, "0")}</b>
                <h3>{t}</h3>
                <p>{x}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="slide" id="s-product" style={{ alignItems: "flex-start" }}>
        <div className="wrap">
          <Num n={4} />
          <h2 style={{ marginTop: 16, marginBottom: 12 }}>Все функции платформы</h2>
          <p className="lead" style={{ marginBottom: 32 }}>
            По ролям. Отмечено, что уже работает в коде MVP, а что запланировано на фазу 2.
          </p>
          <FeatureTabs />
        </div>
      </section>

      <section className="slide light" id="s-market">
        <div className="wrap">
          <Num n={5} />
          <h2 style={{ marginTop: 16, maxWidth: 900 }}>Большой рынок, который уходит от отделки застройщика</h2>
          <div className="cards" style={{ marginTop: 40 }}>
            {investor.market.map((m) => (
              <div className="stat" key={m.value}>
                <b>{m.value}</b>
                <p>{m.label}</p>
                <small>{m.source}</small>
              </div>
            ))}
          </div>
          <p className="note" style={{ marginTop: 32 }}>
            План года 1 (284 договора) — менее 0,5 % потока квартир без отделки в новостройках Москвы; план года 2 (937) — около 1,4 %.
          </p>
        </div>
      </section>

      <section className="slide" id="s-competitors">
        <div className="wrap">
          <Num n={6} />
          <h2 style={{ marginTop: 16, maxWidth: 900 }}>Никто не совмещает резерв денег, технадзор и ежедневный фотоконтроль</h2>
          <div className="scroll-x" style={{ marginTop: 40 }}>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Тип игрока</th>
                  <th>Сильная сторона</th>
                  <th>Чего нет — наш шанс</th>
                </tr>
              </thead>
              <tbody>
                {investor.competitors.map((c) => (
                  <tr key={c.who}>
                    <td>
                      <b>{c.who}</b>
                    </td>
                    <td className="muted">{c.has}</td>
                    <td>{c.lacks}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="slide light" id="s-model">
        <div className="wrap split">
          <div>
            <Num n={7} />
            <h2 style={{ marginTop: 16 }}>Шесть потоков дохода с каждого объекта</h2>
            <p className="lead">Объект: квартира 60 м², работы 1,8 млн ₽, материалы 1,2 млн ₽, цикл около 4 месяцев. Базовый сценарий модели.</p>
            <div className="cards" style={{ marginTop: 32, gridTemplateColumns: "1fr 1fr" }}>
              <div className="stat">
                <b>{rub(unitRevenue)}</b>
                <p>доход с объекта</p>
              </div>
              <div className="stat">
                <b>{rub(investor.unitContribution)}</b>
                <p>вклад после маркетинга и выездов ({rub(investor.unitCost)})</p>
              </div>
            </div>
          </div>
          <div className="panel">
            {investor.unit.map((u) => (
              <div key={u.label} style={{ padding: "10px 0" }}>
                <div className="field-label" style={{ marginBottom: 8 }}>
                  <span>{u.label}</span>
                  <span className="mono" style={{ color: "var(--text)" }}>
                    {rub(u.value)}
                  </span>
                </div>
                <div className="track" style={{ height: 8 }}>
                  <i style={{ left: 0, width: `${(u.value / investor.unit[0].value) * 100}%`, background: "var(--gold)" }} />
                </div>
              </div>
            ))}
            <p className="note">Цифры модели. В пилоте комиссия с бригад 0 %: задача пилота — подтвердить процесс и метрики Gate 1.</p>
          </div>
        </div>
      </section>

      <section className="slide" id="s-plan">
        <div className="wrap">
          <Num n={8} />
          <h2 style={{ marginTop: 16, maxWidth: 900 }}>Положительный поток с 12-го месяца в базовом сценарии</h2>
          <div style={{ marginTop: 40, display: "grid", gap: 16 }}>
            <div className="panel">
              <CashChart />
            </div>
            <div className="scroll-x">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Сценарий</th>
                    <th>Договоры, г1 / г2</th>
                    <th>Выручка г2</th>
                    <th>EBITDA г2</th>
                    <th>Пик дефицита</th>
                  </tr>
                </thead>
                <tbody>
                  {investor.scenarios.map((s) => (
                    <tr key={s.name} className={s.name === "База" ? "hl" : undefined}>
                      <td>
                        <b>{s.name}</b>
                      </td>
                      <td className="n">{s.contracts}</td>
                      <td className="n">{s.rev2} млн ₽</td>
                      <td className="n">{s.ebitda2}</td>
                      <td className="n">{s.peak}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <p className="note" style={{ marginTop: 24 }}>
            Источник — финансовая модель 2.3. Это прогноз, а не обещание доходности. Пессимистичный сценарий (падение продаж на 25 %, маржа
            закупок 1,5 %, CAC 40 тыс. ₽) не выходит в плюс — поэтому транши 2 и 3 привязаны к проверке этих допущений.
          </p>
        </div>
      </section>

      <section className="slide light" id="s-round">
        <div className="wrap">
          <Num n={9} />
          <h2 style={{ marginTop: 16, maxWidth: 900 }}>
            Раунд {mln(investor.round)}: деньги выдаются только после проверки цифр
          </h2>
          <div className="cards" style={{ marginTop: 40 }}>
            {investor.tranches.map((t) => (
              <div className="card" key={t.name}>
                <span className="num">
                  {t.name} · {t.when}
                </span>
                <div className="total" style={{ margin: 0 }}>
                  {mln(t.amount)}
                </div>
                <p>{t.gate}</p>
              </div>
            ))}
          </div>
          <p className="note" style={{ marginTop: 24 }}>
            Пик дефицита {mln(investor.peakDeficit)} + запас 15 %. Если бы разработку заказывали со стороны, понадобилось бы около 30 млн ₽.
          </p>
        </div>
      </section>

      <section className="slide" id="s-status">
        <div className="wrap split">
          <div>
            <Num n={10} />
            <h2 style={{ marginTop: 16 }}>Продукт уже написан. Следующий шаг — пилот</h2>
            <p className="lead">Основатели разработали MVP своими силами, поэтому инвестиции идут на запуск, а не на внешнюю разработку.</p>
          </div>
          <ul className="list">
            {[
              ["check", "MVP: кабинеты, приложение бригады, сметы, резерв и выплаты, технадзор, закупки, камеры, маркетплейс"],
              ["check", `Тестовый стенд на сервере в РФ (152-ФЗ): ${site.domain}`],
              ["check", "Адаптер Т-Банка для безопасной сделки"],
              ["clock", "Договор с банком и тестовые терминалы"],
              ["clock", "Пилот: 8–10 объектов за 3–4 месяца, метрики Gate 1"],
            ].map(([i, t]) => (
              <li key={t}>
                <span style={{ color: i === "check" ? "var(--green)" : "var(--muted)" }}>
                  <Icon name={i} />
                </span>
                {t}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="slide light" id="s-team">
        <div className="wrap">
          <Num n={11} />
          <h2 style={{ marginTop: 16 }}>Команда</h2>
          <div className="cards" style={{ marginTop: 40 }}>
            {investor.team.map((m) => (
              <div className="card" key={m.name}>
                <span className="icon">
                  <Icon name="users" />
                </span>
                <h3 style={{ fontSize: 24 }}>{m.name}</h3>
                <p style={{ color: "var(--text)" }}>{m.role}</p>
                <p>{m.text}</p>
              </div>
            ))}
            <div className="card">
              <span className="icon">
                <Icon name="spark" />
              </span>
              <h3 style={{ fontSize: 24 }}>Пилот</h3>
              <p style={{ color: "var(--text)" }}>7 человек на старте, 14 на масштабе</p>
              <p>Менеджеры закупок и онбординга, эксперты технадзора, QA — по плану меморандума.</p>
            </div>
          </div>
        </div>
      </section>

      <section className="slide" id="s-risks">
        <div className="wrap">
          <Num n={12} />
          <h2 style={{ marginTop: 16 }}>Риски и что мы с ними делаем</h2>
          <div className="scroll-x" style={{ marginTop: 40 }}>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Риск</th>
                  <th>Что делаем</th>
                </tr>
              </thead>
              <tbody>
                {investor.risks.map((r) => (
                  <tr key={r.risk}>
                    <td>
                      <b>{r.risk}</b>
                    </td>
                    <td className="muted">{r.answer}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="slide light" id="s-contact">
        <div className="wrap final" id="zayavka">
          <div>
            <Num n={13} />
            <h2 style={{ marginTop: 16 }}>Обсудим участие</h2>
            <p className="lead">Пришлём меморандум, финансовую модель и доступ к демо всех ролей. Документы — по NDA.</p>
          </div>
          <LeadForm audience="investor" submitLabel="Запросить материалы" />
        </div>
      </section>
    </>
  );
}
