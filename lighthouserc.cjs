const baseUrl = process.env.PERF_BASE_URL || "http://127.0.0.1:5000";

module.exports = {
  ci: {
    collect: {
      url: [
        `${baseUrl}/`,
        `${baseUrl}/dashboard_unificado`,
        `${baseUrl}/calendario`,
        `${baseUrl}/panel_riesgo`,
        `${baseUrl}/flujo_caja/`,
      ],
      numberOfRuns: Number(process.env.LHCI_RUNS || 3),
      puppeteerScript: "./scripts/lighthouse-login.cjs",
      settings: {
        disableStorageReset: true,
        throttlingMethod: "simulate",
      },
    },
    assert: {
      budgetsFile: "./performance-budgets.json",
      assertions: {
        "largest-contentful-paint": [
          "error",
          { maxNumericValue: 2500, aggregationMethod: "median" },
        ],
        "cumulative-layout-shift": [
          "error",
          { maxNumericValue: 0.1, aggregationMethod: "median" },
        ],
        "total-blocking-time": [
          "warn",
          { maxNumericValue: 200, aggregationMethod: "median" },
        ],
      },
    },
    upload: {
      target: "filesystem",
      outputDir: "./reports/lighthouse",
      reportFilenamePattern: "<projectName>-<url>.report.html",
    },
  },
};
