#!/usr/bin/env node
/* Validación visual y de accesibilidad básica con Puppeteer (FASE 21).
 *
 * Uso: BASE_URL=http://127.0.0.1:18082 USER=admin PASS=clave12345 \
 *      OUT_DIR=/tmp/opencode/ui-check node rust/scripts/ui_check.mjs
 *
 * Comprueba en navegador real, para cada página y viewport:
 * - estado HTTP
 * - desbordamiento horizontal accidental (scrollWidth > innerWidth)
 * - inputs/selects/textareas sin nombre accesible
 * - número de h1 (debe ser 1)
 * - botones sin nombre accesible e imágenes sin alt
 * - errores de consola
 * y guarda capturas de pantalla completas.
 */
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import puppeteer from "puppeteer";

// axe-core es obligatorio por defecto para auditoría de accesibilidad (A11Y-03).
// Solo puede omitirse explícitamente con ALLOW_NO_AXE=1 en entornos sin npm.
let axeSource = null;
try {
  axeSource = createRequire(import.meta.url)("axe-core").source;
} catch {
  if (process.env.ALLOW_NO_AXE === "1") {
    console.warn("axe-core no disponible (ALLOW_NO_AXE=1): se omite la auditoría axe");
  } else {
    console.error("axe-core es obligatorio para la auditoría de accesibilidad (instala axe-core o usa ALLOW_NO_AXE=1).");
    process.exit(1);
  }
}

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:18082";
const USER = process.env.USER_NAME ?? "admin";
const PASS = process.env.USER_PASS ?? "clave12345";
const OUT = process.env.OUT_DIR ?? "/tmp/opencode/ui-check";
const THEME = process.env.THEME === "dark" ? "dark" : "light";

const VIEWPORTS = [
  { name: "320", width: 320, height: 640 },
  { name: "360", width: 360, height: 740 },
  { name: "375", width: 375, height: 812 },
  { name: "390", width: 390, height: 844 },
  { name: "412", width: 412, height: 915 },
  { name: "430", width: 430, height: 932 },
  { name: "768", width: 768, height: 1024 },
  { name: "1024", width: 1024, height: 768 },
  { name: "1280", width: 1280, height: 800 },
  { name: "1440", width: 1440, height: 900 },
  { name: "1920", width: 1920, height: 1080 },
];
const ALL = VIEWPORTS.map((v) => v.name);
const MAIN = ["375", "768", "1440"];

const PAGES = [
  { path: "/", name: "dashboard", viewports: ALL },
  { path: "/prestamos", name: "loans", viewports: ALL },
  { path: "/prestamos/nuevo", name: "loan-new", viewports: ALL },
  { path: "/prestamos/1", name: "loan-detail", viewports: ALL },
  { path: "/flujo_caja", name: "cashflow", viewports: ALL },
  { path: "/login", name: "login", viewports: ALL, anonymous: true },
  { path: "/abonar", name: "payment-landing", viewports: MAIN },
  { path: "/abonar?cliente=Ana", name: "payment-filtered", viewports: MAIN },
  { path: "/clientes", name: "clients", viewports: MAIN },
  { path: "/clientes/Ana%20Perez", name: "client-detail", viewports: MAIN },
  { path: "/admin", name: "admin", viewports: MAIN },
  { path: "/admin/usuarios", name: "admin-users", viewports: MAIN },
  { path: "/admin/sesiones", name: "admin-sessions", viewports: MAIN },
  { path: "/admin/auditoria", name: "admin-audit", viewports: MAIN },
  { path: "/riesgo", name: "risk", viewports: MAIN },
  { path: "/consolidacion?cliente=Ana%20Perez", name: "consolidation", viewports: MAIN },
  { path: "/refinanciamiento?cliente=Ana%20Perez", name: "refinancing", viewports: MAIN },
  { path: "/calendario", name: "calendar", viewports: MAIN },
  { path: "/alertas", name: "alerts", viewports: MAIN },
  { path: "/cuenta/2fa", name: "account-2fa", viewports: MAIN },
  { path: "/cuenta/password", name: "account-password", viewports: MAIN },
  { path: "/prestamos/simulador", name: "loan-simulator", viewports: MAIN },
  { path: "/flujo_caja/detallado", name: "cashflow-detailed", viewports: MAIN },
  { path: "/flujo_caja/analizar_prestamo", name: "cashflow-analyze", viewports: MAIN },
  { path: "/admin/backups", name: "admin-backups", viewports: MAIN },
  { path: "/admin/sistema", name: "admin-system", viewports: MAIN },
  { path: "/prestamos/1/editar", name: "loan-edit", viewports: MAIN },
  { path: "/buscar?q=Ana", name: "search", viewports: MAIN },
  { path: "/consolidacion/historial", name: "consolidation-history", viewports: MAIN },
  { path: "/refinanciamiento/historial", name: "refinancing-history", viewports: MAIN },
  { path: "/offline", name: "offline", viewports: MAIN },
];

const AUDIT = () => {
  const doc = document.documentElement;
  const overflow = Math.max(doc.scrollWidth, document.body.scrollWidth) - window.innerWidth;
  const offenders = [];
  if (overflow > 1) {
    const inScroller = (el) => {
      let parent = el.parentElement;
      while (parent) {
        if (/(auto|scroll)/.test(getComputedStyle(parent).overflowX)) return true;
        parent = parent.parentElement;
      }
      return false;
    };
    for (const el of document.querySelectorAll("body *")) {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.right > window.innerWidth + 1 && !inScroller(el)) {
        offenders.push({
          tag: el.tagName.toLowerCase(),
          cls: String(el.className || "").slice(0, 80),
          right: Math.round(rect.right),
        });
        if (offenders.length >= 8) break;
      }
    }
  }
  const unlabeled = [...document.querySelectorAll("input:not([type=hidden]), select, textarea")]
    .filter((el) => {
      if (el.getAttribute("aria-label") || el.getAttribute("aria-labelledby") || el.getAttribute("title")) return false;
      if (el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`)) return false;
      if (el.closest("label")) return false;
      return true;
    })
    .map((el) => `${el.tagName.toLowerCase()}#${el.id || "-"}[name=${el.name || "-"}]`);
  const buttonsWithoutName = [...document.querySelectorAll("button")].filter(
    (b) => !b.textContent.trim() && !b.getAttribute("aria-label"),
  ).length;
  const imgsWithoutAlt = [...document.querySelectorAll("img:not([alt])")].length;
  const h1 = document.querySelectorAll("h1").length;
  // IDs duplicados (HTML inválido; rompe labels y aria-*).
  const ids = [...document.querySelectorAll("[id]")].map((el) => el.id);
  const duplicateIds = [...new Set(ids.filter((id, i) => ids.indexOf(id) !== i))];
  // Formularios anidados (HTML inválido).
  const nestedForms = document.querySelectorAll("form form").length;
  return { overflow, offenders, unlabeled, buttonsWithoutName, imgsWithoutAlt, h1, duplicateIds, nestedForms };
};

await fs.mkdir(OUT, { recursive: true });
const browser = await puppeteer.launch({
  headless: true,
  executablePath: process.env.CHROME ?? "/usr/bin/chromium",
  args: ["--no-sandbox"],
  // Las capturas a página completa de páginas largas pueden tardar.
  protocolTimeout: 180_000,
});
const report = { base: BASE, theme: THEME, startedAt: new Date().toISOString(), results: [], consoleErrors: [] };

try {
  const login = await browser.newPage();
  login.on("pageerror", (error) => report.consoleErrors.push({ page: "login", error: String(error) }));
  await login.setViewport({ width: 390, height: 844 });
  await login.goto(`${BASE}/login`, { waitUntil: "networkidle0" });
  await login.type("#username", USER);
  await login.type("#password", PASS);
  await Promise.all([
    login.waitForNavigation({ waitUntil: "networkidle0" }),
    login.click('form[action="/login"] button[type=submit]'),
  ]);
  const cookies = await login.cookies();
  await login.close();
  if (!cookies.some((c) => c.name === "session")) {
    throw new Error("no se obtuvo cookie de sesión tras el login");
  }

  const page = await browser.newPage();
  // Capturas deterministas: sin animaciones de entrada ni transiciones.
  await page.emulateMediaFeatures([
    { name: "prefers-reduced-motion", value: "reduce" },
  ]);
  if (THEME === "dark") {
    await page.evaluateOnNewDocument(() => {
      try { localStorage.setItem("theme", "dark"); } catch { /* sin almacenamiento */ }
    });
  }
  page.on("pageerror", (error) => report.consoleErrors.push({ page: page.url(), error: String(error) }));
  page.on("response", (response) => {
    if (response.status() >= 400) {
      report.consoleErrors.push({
        page: page.url(),
        error: `HTTP ${response.status()} ${response.url()}`,
      });
    }
  });
  page.on("console", (message) => {
    if (message.type() === "error") {
      report.consoleErrors.push({ page: page.url(), error: message.text() });
    }
  });
  await page.setCookie(...cookies);

  for (const target of PAGES) {
    for (const viewportName of target.viewports) {
      const viewport = VIEWPORTS.find((v) => v.name === viewportName);
      await page.setViewport({ width: viewport.width, height: viewport.height });
      let status = 0;
      try {
        const response = await page.goto(`${BASE}${target.path}`, { waitUntil: "networkidle0" });
        status = response ? response.status() : 0;
      } catch (error) {
        report.results.push({ page: target.path, viewport: viewportName, error: String(error) });
        continue;
      }
      const audit = await page.evaluate(AUDIT);
      const file = path.join(OUT, `${target.name}-${viewportName}-${THEME}.png`);
      await page.screenshot({ path: file, fullPage: true });
      report.results.push({ page: target.path, viewport: viewportName, status, ...audit, screenshot: file });
      // Captura de la hoja del menú abierto en móvil (en escritorio la
      // navegación vive en la barra lateral, siempre visible).
      if (target.name === "dashboard" && viewportName === "375") {
        const selector = ".menu-details--bottom summary";
        await page.click(selector);
        await page.screenshot({
          path: path.join(OUT, `menu-${viewportName}-${THEME}.png`),
          fullPage: false,
        });
        await page.click(selector);
      }
    }
  }
  await page.close();

  // Segunda pasada: axe en una página con la CSP desactivada (sus estilos
  // inyectados no ensucian los errores de consola de la página real).
  if (axeSource) {
    const axePage = await browser.newPage();
    await axePage.setBypassCSP(true);
    await axePage.setCookie(...cookies);
    for (const target of PAGES) {
      for (const viewportName of target.viewports.filter((v) => MAIN.includes(v))) {
        const viewport = VIEWPORTS.find((v) => v.name === viewportName);
        await axePage.setViewport({ width: viewport.width, height: viewport.height });
        await axePage.goto(`${BASE}${target.path}`, { waitUntil: "networkidle0" });
        await axePage.evaluate(axeSource);
        const violations = await axePage.evaluate(async () => {
          const result = await window.axe.run(document, {
            runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] },
          });
          return result.violations.map((v) => ({
            id: v.id,
            impact: v.impact,
            help: v.help,
            nodes: v.nodes.length,
            targets: v.nodes.slice(0, 3).map((n) => n.target.join(" ")),
          }));
        });
        for (const violation of violations) {
          report.results.push({ page: target.path, viewport: viewportName, axeViolations: [violation] });
        }
        if (violations.length === 0) {
          report.results.push({ page: target.path, viewport: viewportName, axeViolations: [] });
        }
      }
    }
    await axePage.close();
  }

  // Prueba real de la cola offline: alta sin conexión → encolada → al
  // volver la red se sincroniza y el servidor la confirma.
  const offlinePage = await browser.newPage();
  await offlinePage.setCookie(...cookies);
  await offlinePage.setViewport({ width: 390, height: 844 });
  offlinePage.on("dialog", (dialog) => dialog.accept().catch(() => {}));
  await offlinePage.goto(`${BASE}/prestamos/nuevo`, { waitUntil: "networkidle0" });
  await offlinePage.setOfflineMode(true);
  await offlinePage.type("#nombre_cliente", "Offline Prueba");
  await offlinePage.type("#monto", "750");
  await offlinePage.type("#interes", "2.5");
  await offlinePage.click('form[data-offline-queue] button[type=submit]');
  await new Promise((resolve) => setTimeout(resolve, 400));
  const queued = await offlinePage.evaluate(
    () => JSON.parse(localStorage.getItem("offline_queue") || "[]").length,
  );
  await offlinePage.setOfflineMode(false);
  let remaining = queued;
  for (let i = 0; i < 60 && remaining > 0; i++) {
    await new Promise((resolve) => setTimeout(resolve, 250));
    remaining = await offlinePage
      .evaluate(() => JSON.parse(localStorage.getItem("offline_queue") || "[]").length)
      .catch(() => 0);
  }
  report.offlineQueue = { queued, remaining };
  await offlinePage.close();
} finally {
  await browser.close();
  report.finishedAt = new Date().toISOString();
  await fs.writeFile(path.join(OUT, `report-${THEME}.json`), JSON.stringify(report, null, 2));
}

const captures = report.results.filter((r) => r.screenshot);
const problems = captures.filter(
  (r) =>
    r.error ||
    r.status !== 200 ||
    r.overflow > 1 ||
    (r.unlabeled?.length ?? 0) > 0 ||
    r.h1 !== 1 ||
    r.buttonsWithoutName > 0 ||
    r.imgsWithoutAlt > 0 ||
    (r.duplicateIds?.length ?? 0) > 0 ||
    r.nestedForms > 0,
);
const axeViolations = report.results.flatMap((r) => r.axeViolations ?? []);
console.log(
  `Capturas: ${captures.length} · con problemas: ${problems.length} · violaciones axe: ${axeViolations.length} · errores de consola: ${report.consoleErrors.length}`,
);
if (report.offlineQueue) {
  console.log(
    `Cola offline: encoladas ${report.offlineQueue.queued} · pendientes tras reconectar ${report.offlineQueue.remaining}`,
  );
}
for (const problem of problems.slice(0, 40)) {
  console.log(JSON.stringify(problem));
}
for (const violation of axeViolations.slice(0, 40)) {
  console.log("AXE", JSON.stringify(violation));
}
for (const error of report.consoleErrors.slice(0, 20)) {
  console.log("CONSOLA", JSON.stringify(error));
}
