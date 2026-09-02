const baseUrl = process.env.PERF_BASE_URL || "http://127.0.0.1:5000";
const username = process.env.PERF_ADMIN_USERNAME || "perf_admin";
const password = process.env.PERF_ADMIN_PASSWORD;

module.exports = async (browser) => {
  if (!password) {
    throw new Error("PERF_ADMIN_PASSWORD es obligatorio para Lighthouse autenticado");
  }

  const page = await browser.newPage();
  await page.goto(`${baseUrl}/auth/login`, { waitUntil: "networkidle0" });
  await page.type("#username", username);
  await page.type("#password", password);
  await Promise.all([
    page.waitForNavigation({ waitUntil: "networkidle0" }),
    page.click("#loginButton"),
  ]);

  if (page.url().includes("/auth/verify_2fa")) {
    throw new Error(
      "El usuario E2E requiere 2FA; usa FLASK_ENV=performance y REQUIRE_2FA=False"
    );
  }

  await page.close();
};
