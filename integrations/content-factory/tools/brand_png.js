// Картинки бренда для роликов контент-завода: логотип в угол и финальная заставка.
// Запуск из корня репозитория: node integrations/content-factory/tools/brand_png.js
// Пишет web/public/brand/<стиль>/video-logo.png, video-end-v.png (9:16), video-end-h.png (16:9).
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

// Тёмный фон стиля и логотип для тёмного фона — как в web/data/brands.ts.
const BRANDS = {
  ma: { dark: "#1E1E1C", logo: "logo-inverse.svg" },
  tide: { dark: "#0E332A", logo: "logo-inverse.svg" },
  titanium: { dark: "#0B0C0E", logo: "logo.svg" },
  faza: { dark: "#141B2D", logo: "logo-inverse.svg" },
  storony: { dark: "#1D1F24", logo: "logo-inverse.svg" },
};

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  for (const [key, b] of Object.entries(BRANDS)) {
    const dir = path.join("web/public/brand", key);
    const svg = fs.readFileSync(path.join(dir, b.logo), "utf8");
    const uri = "data:image/svg+xml;base64," + Buffer.from(svg).toString("base64");
    const shot = async (file, w, h, bg, logoW) => {
      await page.setViewportSize({ width: w, height: h });
      await page.setContent(
        `<html><body style="margin:0;width:${w}px;height:${h}px;display:flex;align-items:center;justify-content:center;background:${bg}"><img src="${uri}" style="width:${logoW}px"></body></html>`,
      );
      await page.waitForTimeout(100);
      await page.screenshot({ path: path.join(dir, file), omitBackground: bg === "transparent" });
    };
    // Логотип в угол: прозрачный фон, лёгкая тень, чтобы читался на светлых кадрах.
    await page.setViewportSize({ width: 640, height: 120 });
    await page.setContent(
      `<html><body style="margin:0;width:640px;height:120px;display:flex;align-items:center;justify-content:center;background:transparent"><img src="${uri}" style="width:600px;filter:drop-shadow(0 2px 6px rgba(0,0,0,.55))"></body></html>`,
    );
    await page.waitForTimeout(100);
    await page.screenshot({ path: path.join(dir, "video-logo.png"), omitBackground: true });
    await shot("video-end-v.png", 1080, 1920, b.dark, 820);
    await shot("video-end-h.png", 1920, 1080, b.dark, 1000);
    console.log("ok", key);
  }
  await browser.close();
})();
