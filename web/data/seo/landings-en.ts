// English landing pages for international visitors (UAE, Southeast Asia, CIS).
// Turnkey renovation with platform crews currently runs in the Moscow region; supervision of the
// client's own contractor ("Nadzor") works in other countries with local tariffs.

import { site } from "@/data/site";

import type { Landing } from "./types";

const REGION_EN = "Moscow and the Moscow region";

export const landingsEn: Landing[] = [
  {
    slug: "turnkey-renovation",
    lang: "en",
    audience: "client",
    short: "Turnkey renovation",
    serviceType: "Turnkey apartment renovation",
    title: "Turnkey apartment renovation, pay only for accepted work",
    description:
      "Turnkey renovation with a design project and estimate, vetted crews, expert acceptance of every stage and daily photo reports. Pay only for accepted work.",
    eyebrow: "Turnkey renovation",
    h1: "Turnkey renovation where you pay only for work that has been accepted",
    lead: "From idea to completion in one place: measurements, a design project with a cost estimate, choosing a crew, materials and acceptance of every stage. Stage money is held in a bank reserve and released to the crew only after the expert and you accept the work.",
    keywords: [
      "turnkey apartment renovation",
      "turnkey renovation company",
      "apartment renovation with design project",
      "renovation with staged payments",
      "full home renovation service",
    ],
    facts: [
      { b: "Fixed estimate", s: "before work starts" },
      { b: "Staged payments", s: "only for accepted work" },
      { b: "Daily photos", s: "plus on-site cameras" },
    ],
    benefits: [
      { title: "Pay for results, not upfront", text: "Before each stage you reserve its cost in a partner bank. The crew sees the money is there and receives it only after acceptance." },
      { title: "An estimate you can check", text: "The design project is built together with the estimate: every item is tied to a room, a material and a quantity." },
      { title: "You always have a choice", text: "Vetted crews quote on the same estimate. If a crew underperforms, it can be replaced without starting over." },
      { title: "An expert on your side", text: "The expert measures, inspects hidden work and accepts every stage against a technical spec. They are not paid by the crew." },
    ],
    sections: [
      {
        h2: "What turnkey renovation includes",
        list: [
          "Expert site visit and measurements",
          "Design project with visualisation and a detailed estimate",
          "Vetted crew and a contract signed by both sides",
          "Rough work, engineering systems and finishing",
          "Materials purchased and delivered per the estimate",
          "Expert acceptance of every stage with photo reports",
        ],
      },
      {
        h2: "Where it is available",
        p: [
          `Turnkey renovation with platform crews is currently available in ${REGION_EN}. In other countries you can use the Supervision model: our expert oversees your own contractor and you pay them only for accepted stages.`,
        ],
      },
    ],
    faq: [
      { q: "Do I pay the crew an advance?", a: "No. You reserve the cost of a stage in a partner bank before it starts. The crew is paid after the stage is accepted and the act is signed." },
      { q: "What if the crew misses deadlines or does poor work?", a: "The expert will not accept the stage until issues are fixed, and the money stays in reserve. An underperforming crew can be replaced." },
      { q: "Can I follow the renovation remotely?", a: "Yes. Daily photo reports, cameras, the schedule and payments are all in your online account." },
    ],
    cta: { title: "Talk to us", text: "Message us on WhatsApp or Telegram, or email us. We will answer in English.", button: "Contact us" },
    extra: { href: "/nadzor?lang=en", label: "Supervision model" },
    related: ["renovation-supervision", "design-project-with-estimate", "renovation-inspection"],
    articles: [],
    alt: "remont-kvartiry-pod-klyuch",
  },
  {
    slug: "renovation-supervision",
    lang: "en",
    audience: "client",
    short: "Renovation supervision",
    serviceType: "Renovation technical supervision",
    title: "Renovation supervision: an expert oversees your contractor",
    description:
      "Independent technical supervision of your renovation: stage inspections, photo and estimate checks, a clear pay / don't pay signal. Pay your contractor directly.",
    eyebrow: "Supervision",
    h1: "Renovation supervision: your contractor, our expert",
    lead: "Already have a contractor, or can't visit the site often? An expert inspects every stage, reviews photo reports and estimates, and tells you whether it is safe to pay.",
    keywords: [
      "renovation supervision",
      "renovation project management service",
      "independent renovation inspector",
      "contractor supervision home renovation",
      "remote renovation management",
    ],
    facts: [
      { b: "Your contractor", s: "paid directly by you" },
      { b: "Pay / don't pay", s: "after every stage" },
      { b: "Online control", s: "photos, cameras, estimate" },
    ],
    benefits: [
      { title: "Pay only for accepted work", text: "After each inspection you get a clear signal: pay or not, and why. You pay the contractor directly." },
      { title: "Estimate and purchase checks", text: "The expert checks quantities and prices in the contractor's estimates and invoices." },
      { title: "No need to be on site", text: "Photo reports, cameras and the stage schedule in your account. Useful if you live in another city or country." },
      { title: "A CRM for your renovation", text: "Stages, documents, payments and messages in one place, with a separate account for your contractor." },
    ],
    sections: [
      {
        h2: "What the supervising expert does",
        list: [
          "Records the starting condition of the property",
          "Reviews the contractor's estimate and schedule",
          "Accepts each stage, including hidden work before it is covered",
          "Reviews daily photo reports and answers questions",
          "Logs defects with photos and checks they are fixed",
        ],
      },
      {
        h2: "Tariffs by country",
        p: ["Supervision tariffs depend on the country and the size of the property. See the Supervision page to pick your country and view prices."],
      },
    ],
    faq: [
      { q: "Can I add supervision to a renovation already in progress?", a: "Yes. The expert records the current state, checks what can still be checked and supervises the remaining stages." },
      { q: "Which countries do you cover?", a: "Tariffs are set per country. Contact us with your city and we will confirm availability." },
      { q: "Is the expert independent from my contractor?", a: "Yes. The expert works for you and is not paid by the contractor." },
    ],
    cta: { title: "Add supervision to your renovation", text: "Message us on WhatsApp or Telegram, or email us with your city and property size.", button: "Contact us" },
    extra: { href: "/nadzor?lang=en", label: "Supervision tariffs" },
    related: ["renovation-inspection", "turnkey-renovation"],
    articles: [],
    alt: "tehnadzor-za-remontom",
  },
  {
    slug: "renovation-inspection",
    lang: "en",
    audience: "client",
    short: "Renovation inspection",
    serviceType: "Renovation stage inspection and acceptance",
    title: "Renovation inspection and stage acceptance by an expert",
    description:
      "Expert acceptance of every renovation stage: measurements, hidden work checks, a defect list with photos. The crew is paid only after acceptance.",
    eyebrow: "Inspection",
    h1: "Renovation inspection: every stage checked before payment",
    lead: "The expert checks the crew's work against a technical spec, logs defects and signs off the stage. Until it is accepted, the money stays in reserve.",
    keywords: ["renovation inspection", "renovation quality check", "hidden works inspection", "contractor work acceptance", "snagging inspection apartment"],
    facts: [
      { b: "Technical specs", s: "tolerances known upfront" },
      { b: "Hidden work", s: "checked before covering" },
      { b: "Money in reserve", s: "until sign-off" },
    ],
    benefits: [
      { title: "Checked before it's covered", text: "Wiring, pipes, waterproofing and screed are inspected before finishing. Photos of hidden work stay in your account." },
      { title: "Clear criteria", text: "Every stage has a technical spec with tolerances. The crew knows them before starting." },
      { title: "Defects with photos", text: "Each issue is logged with a photo and its location on the plan, then re-checked after the fix." },
    ],
    sections: [
      {
        h2: "What the expert checks",
        list: ["Walls, floors and corners: level and geometry", "Electrical routes, boxes and the panel", "Plumbing layout, slopes and pressure test", "Bathroom waterproofing", "Tiling, joints and hollow spots", "Finishing and match with the design project"],
      },
    ],
    faq: [
      { q: "How many inspections does a renovation need?", a: "Usually one per key stage: rough work, engineering before covering, tiling and finishing. The exact number is in the contract." },
      { q: "Can you inspect a finished renovation?", a: "Visible work, yes. Hidden work is harder to check after it is covered, so it is best to involve the expert from the start." },
    ],
    cta: { title: "Need an inspection?", text: "Message us on WhatsApp or Telegram, or email us with your city and stage of work.", button: "Contact us" },
    extra: { href: "/nadzor?lang=en", label: "Supervision model" },
    related: ["renovation-supervision", "turnkey-renovation"],
    articles: [],
    alt: "priemka-remonta",
  },
  {
    slug: "design-project-with-estimate",
    lang: "en",
    audience: "client",
    short: "Design project with estimate",
    serviceType: "Interior design project with cost estimate",
    title: "Interior design project with a cost estimate and visualisation",
    description:
      "An interior design project built together with the renovation estimate: layout, materials, room visualisation and live recalculation when you change materials.",
    eyebrow: "Design project",
    h1: "A design project with an estimate: see how it looks and what it costs",
    lead: "Layout, materials and visualisation of every room are built together with the estimate. Change a tile or a light fitting and the estimate updates immediately.",
    keywords: ["interior design project with estimate", "apartment design and renovation cost", "online interior design with visualisation", "renovation cost estimate from design"],
    facts: [
      { b: "Design + estimate", s: "in one place" },
      { b: "Visualisation", s: "images and video" },
      { b: "Live recalculation", s: "when materials change" },
    ],
    benefits: [
      { title: "Estimate follows the design", text: "Every material and job in the design goes into the estimate with a quantity and price." },
      { title: "AI designer or a human one", text: "Start with Mira, our virtual designer, or work with a human designer for complex interiors." },
      { title: "Ready for the crew", text: "Drawings and the estimate go straight to crews, so quotes are compared on the same scope." },
    ],
    sections: [
      {
        h2: "What is included",
        list: ["Measured plan", "Layout and furniture plan", "Electrical and plumbing plans", "Finishing materials", "Room visualisations", "Estimate of works and materials"],
      },
    ],
    faq: [
      { q: "Can I order only the design project?", a: "Yes. The project and estimate are yours and can be handed to any contractor." },
      { q: "Is it available in English?", a: "Contact us and we will confirm the language and format for your country." },
    ],
    cta: { title: "Start your design project", text: "Message us on WhatsApp or Telegram, or email us.", button: "Contact us" },
    related: ["turnkey-renovation", "renovation-supervision"],
    articles: [],
    alt: "dizayn-proekt-so-smetoy",
  },
  {
    slug: "contractor-jobs",
    lang: "en",
    audience: "builder",
    short: "Jobs for contractors",
    serviceType: "Renovation jobs for crews and contractors",
    title: "Renovation jobs for crews with payment held in reserve",
    description:
      "Renovation jobs for crews and tradespeople: projects with a ready estimate, stage money reserved before work starts, payment after acceptance.",
    eyebrow: "For contractors",
    h1: "Renovation jobs where the money is reserved before you start",
    lead: `The platform brings clients with a ready design project and estimate. Before each stage the client reserves the money; after acceptance you are paid. ${site.builderFeeShort} commission during the pilot.`,
    keywords: ["renovation jobs for contractors", "jobs for renovation crews", "find renovation clients", "contractor leads apartment renovation"],
    facts: [
      { b: "Money reserved", s: "before each stage" },
      { b: site.builderFeeShort, s: "pilot commission" },
      { b: "Ready estimate", s: "before you quote" },
    ],
    benefits: [
      { title: "No need to hunt for clients", text: "Jobs come from the platform, with measurements and estimates already done." },
      { title: "No chasing payments", text: "The stage cost is reserved in a bank before work starts and released after acceptance." },
      { title: "Clear scope", text: "Design project, estimate with quantities and technical specs with tolerances." },
    ],
    sections: [
      {
        h2: "Where jobs are available",
        p: [`Platform jobs are currently in ${REGION_EN}. Elsewhere, your clients can invite you through the Supervision model.`],
      },
    ],
    faq: [
      { q: "How much does the platform charge?", a: "No commission during the pilot. Terms after the pilot will be set out in the contract in advance." },
      { q: "When do I get paid?", a: "After the expert accepts the stage and the client signs the act. The money is already held in reserve." },
    ],
    cta: { title: "Join as a contractor", text: "Message us on WhatsApp or Telegram, or email us with your trade and city.", button: "Contact us" },
    related: ["renovation-supervision"],
    articles: [],
    alt: "rabota-dlya-brigad",
  },
];
