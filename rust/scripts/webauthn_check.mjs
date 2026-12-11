#!/usr/bin/env node
/* Verificación real del acceso con huella (WebAuthn) en Chromium.
 *
 * Usa el autenticador virtual de Chrome DevTools (huella simulada que verifica
 * al usuario) contra un servidor Rust real con una BD temporal:
 *  1. login con contraseña
 *  2. registro de una huella en /cuenta/huella
 *  3. inactividad > PASSKEY_LOCK_MINUTES → /bloqueo
 *  4. desbloqueo con la huella → vuelve a la página pedida
 *  5. navegación inmediata posterior → NO vuelve a pedir la huella
 *
 * Uso: BASE_URL=http://localhost:18083 APP_USER=admin APP_PASSWORD=clave12345 \
 *      node rust/scripts/webauthn_check.mjs
 */
import puppeteer from "puppeteer";

const BASE = process.env.BASE_URL ?? "http://localhost:18083";
const USER = process.env.APP_USER ?? "admin";
const PASSWORD = process.env.APP_PASSWORD ?? "clave12345";
// Segundos de espera: debe superar la ventana (PASSKEY_LOCK_MINUTES, mínimo 1).
const IDLE_WAIT_MS = Number(process.env.IDLE_WAIT_MS ?? 65000);

const step = (message) => console.log(`[webauthn] ${message}`);
const fail = (message) => {
  throw new Error(message);
};

const browser = await puppeteer.launch({
  headless: "new",
  executablePath: process.env.CHROME || undefined,
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});
let failed = false;
try {
  const page = await browser.newPage();
  const client = await page.createCDPSession();
  await client.send("WebAuthn.enable");
  const { authenticatorId } = await client.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      // La "huella" siempre verifica al usuario, como un lector biométrico.
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  });
  step(`autenticador virtual activo (${authenticatorId})`);

  // 1. Login con contraseña.
  await page.goto(`${BASE}/login`, { waitUntil: "networkidle0" });
  await page.type("#username", USER);
  await page.type("#password", PASSWORD);
  await Promise.all([
    page.waitForNavigation({ waitUntil: "networkidle0" }),
    page.click("button[type=submit]"),
  ]);
  if (page.url().includes("/login")) fail(`el login falló: ${page.url()}`);
  step(`login correcto: ${page.url()}`);

  // 2. Registro de la huella.
  await page.goto(`${BASE}/cuenta/huella`, { waitUntil: "networkidle0" });
  await page.type("#passkey-name", "Navegador de prueba");
  await Promise.all([
    page.waitForNavigation({ waitUntil: "networkidle0" }),
    page.click("[data-webauthn-register-button]"),
  ]);
  const registered = await page.content();
  if (!registered.includes("Navegador de prueba")) {
    fail("la huella no aparece listada tras registrarla");
  }
  step("huella registrada y listada en la cuenta");

  // 3. Inactividad: vence la ventana de desbloqueo.
  step(`esperando ${Math.round(IDLE_WAIT_MS / 1000)} s de inactividad…`);
  await new Promise((resolve) => setTimeout(resolve, IDLE_WAIT_MS));
  await page.goto(`${BASE}/prestamos`, { waitUntil: "networkidle0" });
  if (!page.url().includes("/bloqueo")) {
    fail(`se esperaba la pantalla de bloqueo, se llegó a ${page.url()}`);
  }
  step(`bloqueado tras inactividad: ${page.url()}`);

  // 4. Desbloqueo con la huella virtual.
  await Promise.all([
    page.waitForNavigation({ waitUntil: "networkidle0" }),
    page.click("[data-webauthn-unlock-button]"),
  ]);
  if (!page.url().includes("/prestamos")) {
    fail(`no volvió a la página pedida tras desbloquear: ${page.url()}`);
  }
  step("desbloqueado con huella y redirigido a /prestamos");

  // 5. Acceso inmediato: no se pide la huella otra vez.
  await page.goto(`${BASE}/clientes`, { waitUntil: "networkidle0" });
  if (page.url().includes("/bloqueo")) {
    fail("volvió a pedir la huella demasiado pronto");
  }
  step("acceso inmediato sin pedir huella de nuevo");
  step("TODO CORRECTO");
} catch (error) {
  failed = true;
  console.error(`[webauthn] ERROR: ${error.message}`);
} finally {
  await browser.close();
}
process.exit(failed ? 1 : 0);
