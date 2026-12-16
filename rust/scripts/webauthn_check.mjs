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
 * Uso: BASE_URL=http://localhost:18083 APP_USER=admin APP_PASSWORD=clave123456789 \
 *      node rust/scripts/webauthn_check.mjs
 */
import puppeteer from "puppeteer";

const BASE = process.env.BASE_URL ?? "http://localhost:18083";
const USER = process.env.APP_USER ?? "admin";
const PASSWORD = process.env.APP_PASSWORD ?? "clave123456789";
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
  await page.type("#passkey-password", PASSWORD);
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
  const session = async () => (await page.cookies()).find(c => c.name === "session");
  const original = await session();
  if (!original?.httpOnly || Math.abs(original.expires - Date.now()/1000 - 604800) > 180) {
    fail("la sesión estándar no dura siete días");
  }
  await page.evaluate(() => fetch("/logout", { method: "POST" }));
  await page.goto(BASE + "/", { waitUntil: "networkidle0" });
  if (await session() || !page.url().endsWith("/login")) fail("logout no eliminó la sesión");

  const biometricLogin = async () => {
    await Promise.all([
      page.waitForNavigation({ waitUntil: "networkidle0", timeout: 10000 }),
      page.click("[data-login] button"),
    ]);
    if (page.url() !== BASE + "/" || !(await session())) fail("falló login con huella");
  };
  await page.click('input[name="remember"]');
  await biometricLogin();
  const remembered = await session();
  if (remembered.value === original.value || remembered.expires - Date.now()/1000 < 2591900) {
    fail("no creó una nueva sesión persistente");
  }
  step("reingreso biométrico tras logout con Mantener sesión");
  await page.deleteCookie({ name: "session", url: BASE });
  await page.goto(BASE + "/", { waitUntil: "networkidle0" });
  await biometricLogin();
  if ((await session()).value === remembered.value) fail("se reutilizó la sesión anterior");
  step("reingreso biométrico tras pérdida de cookie sin usuario ni contraseña");
  // Solo el script local de pruebas proporciona la base temporal.
  if (process.env.WEBAUTHN_TEST_DB) {
    const { DatabaseSync } = await import("node:sqlite");
    const db = new DatabaseSync(process.env.WEBAUTHN_TEST_DB);
    try {
      db.exec("UPDATE active_sessions SET expires_at = '2000-01-01 00:00:00'");
      await page.goto(BASE + "/", { waitUntil: "networkidle0" });
      if (!page.url().endsWith("/login")) fail("se aceptó una sesión vencida");
      await biometricLogin();
      step("reingreso tras expiración en el servidor");
      await page.evaluate(() => fetch("/logout", { method: "POST" }));
      db.exec("UPDATE usuarios SET totp_enabled = 1 WHERE id = 1");
      await page.goto(BASE + "/login", { waitUntil: "networkidle0" });
      await Promise.all([
        page.waitForNavigation({ waitUntil: "networkidle0", timeout: 10000 }),
        page.click("[data-login] button"),
      ]);
      if (!page.url().endsWith("/login/2fa") || await session()) fail("se omitió TOTP");
      step("la huella respeta la verificación en dos pasos");
      db.exec("DELETE FROM passkeys");
      await page.goto(BASE + "/login", { waitUntil: "networkidle0" });
      if (await page.$("[data-login]")) fail("se ofreció una passkey eliminada");
      step("la huella eliminada ya no se ofrece");
    } finally {
      db.close();
    }
  }
  step("TODO CORRECTO");
} catch (error) {
  failed = true;
  console.error(`[webauthn] ERROR: ${error.message}`);
} finally {
  await browser.close();
}
process.exit(failed ? 1 : 0);
