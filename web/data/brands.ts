// Пять фирменных стилей Moonra. Какой включён — выбирает администратор в админке
// (вкладка «Фирменный стиль»), выбор хранится на сервере и действует для всех сразу.
// Цвета и шрифты каждого стиля — app/brands.css, файлы логотипов — public/brand/<ключ>/.

export type BrandKey = "ma" | "tide" | "titanium" | "faza" | "storony";

export const DEFAULT_BRAND: BrandKey = "faza";

export type Brand = {
  key: BrandKey;
  num: number;
  name: string;
  idea: string;
  font: string;
  // Шрифт заголовков для образца в админке (CSS font-family) и его насыщенность.
  fontCss: string;
  headWeight: number;
  // Фон тёмных и светлых блоков — для превью логотипа.
  dark: string;
  light: string;
  palette: { name: string; hex: string }[];
  // Логотип для тёмного и светлого фона.
  logoOnDark: string;
  logoOnLight: string;
  znakOnLight: string;
};

const files = (key: BrandKey, darkIsInverse = true) => ({
  logoOnDark: `/brand/${key}/${darkIsInverse ? "logo-inverse" : "logo"}.svg`,
  logoOnLight: `/brand/${key}/${darkIsInverse ? "logo" : "logo-inverse"}.svg`,
  znakOnLight: `/brand/${key}/${darkIsInverse ? "znak" : "znak-inverse"}.svg`,
});

export const brands: Brand[] = [
  {
    key: "ma",
    num: 1,
    name: "Ма (Интервал)",
    idea: "Японская пауза и тишина: тонкий незамкнутый круг и воздух вместо второй «o».",
    font: "Commissioner",
    fontCss: '"Commissioner", sans-serif',
    headWeight: 300,
    dark: "#1E1E1C",
    light: "#EFECE4",
    palette: [
      { name: "Бумага васи", hex: "#EFECE4" },
      { name: "Тушь суми", hex: "#1E1E1C" },
      { name: "Каменный мох", hex: "#6D7267" },
      { name: "Бледный песок", hex: "#D6CFC2" },
    ],
    ...files("ma"),
  },
  {
    key: "tide",
    num: 2,
    name: "Скульптурный прилив",
    idea: "Органический футуризм: две перетекающие капли, мягкие формы, изумруд и жемчуг.",
    font: "Rubik",
    fontCss: '"Rubik", sans-serif',
    headWeight: 500,
    dark: "#0E332A",
    light: "#F6F4EF",
    palette: [
      { name: "Глубокий изумруд", hex: "#0E332A" },
      { name: "Туманное серебро", hex: "#DDE3E0" },
      { name: "Тёплый жемчуг", hex: "#F6F4EF" },
      { name: "Приглушённый шалфей", hex: "#6E857B" },
    ],
    ...files("tide"),
  },
  {
    key: "titanium",
    num: 3,
    name: "Жидкий титан",
    idea: "Аэрокосмическая роскошь: сцепленные кольца, обсидиан, титан и кобальт.",
    font: "Unbounded + Manrope",
    fontCss: '"Unbounded", sans-serif',
    headWeight: 400,
    dark: "#0B0C0E",
    light: "#E8ECEF",
    palette: [
      { name: "Обсидиан", hex: "#0B0C0E" },
      { name: "Титан Grade-5", hex: "#8D939B" },
      { name: "Зеркальный хром", hex: "#E8ECEF" },
      { name: "Ледяной кобальт", hex: "#2D5BFF" },
    ],
    ...files("titanium", false),
  },
  {
    key: "faza",
    num: 4,
    name: "Фаза",
    idea: "Фазы луны как этапы ремонта: ночное небо, лунный камень и латунь.",
    font: "Manrope",
    fontCss: '"Manrope", sans-serif',
    headWeight: 700,
    dark: "#141B2D",
    light: "#ECE8DF",
    palette: [
      { name: "Ночное небо", hex: "#141B2D" },
      { name: "Лунный камень", hex: "#ECE8DF" },
      { name: "Латунь", hex: "#B8925A" },
      { name: "Сумерки", hex: "#5A6478" },
    ],
    ...files("faza"),
  },
  {
    key: "storony",
    num: 5,
    name: "Две стороны",
    idea: "Заказчик и мастер встречаются в одной точке: два круга и жёлтая линза между ними.",
    font: "Golos Text",
    fontCss: '"Golos Text", sans-serif',
    headWeight: 600,
    dark: "#1D1F24",
    light: "#F6F5F1",
    palette: [
      { name: "Мел", hex: "#F6F5F1" },
      { name: "Графит", hex: "#1D1F24" },
      { name: "Лунный жёлтый", hex: "#FFC531" },
      { name: "Штукатурка", hex: "#C9C5BB" },
    ],
    ...files("storony"),
  },
];

export const isBrand = (v: unknown): v is BrandKey => brands.some((b) => b.key === v);
export const brandByKey = (k: BrandKey) => brands.find((b) => b.key === k) ?? brands[3];
