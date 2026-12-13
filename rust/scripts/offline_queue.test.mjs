import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const appJsPath = path.resolve(
  import.meta.dirname,
  "../crates/web/static/js/app.js",
);
const appJsSource = fs.readFileSync(appJsPath, "utf8");

function createSandbox({ userId = "user-a", onLine = true, fetchImpl } = {}) {
  const store = new Map();
  const listeners = { document: [], window: [] };
  const alerts = [];
  const confirms = [];
  let reloaded = 0;
  let confirmResult = true;

  const makeEl = (tag) => ({
    tagName: tag.toUpperCase(),
    id: "",
    className: "",
    hidden: false,
    textContent: "",
    dataset: {},
    attributes: {},
    children: [],
    setAttribute(k, v) {
      this.attributes[k] = String(v);
    },
    getAttribute(k) {
      return this.attributes[k] ?? null;
    },
    append(...nodes) {
      this.children.push(...nodes);
    },
    appendChild(node) {
      this.children.push(node);
      return node;
    },
    addEventListener() {},
    querySelector() {
      return null;
    },
    querySelectorAll() {
      return [];
    },
    closest() {
      return null;
    },
  });

  const elementsById = new Map();
  const body = makeEl("body");
  body.dataset.userId = userId;
  body.appendChild = (node) => {
    if (node.id) elementsById.set(node.id, node);
    body.children.push(node);
    return node;
  };

  const document = {
    readyState: "loading",
    documentElement: makeEl("html"),
    body,
    getElementById(id) {
      return elementsById.get(id) || null;
    },
    createElement: makeEl,
    querySelector() {
      return null;
    },
    querySelectorAll() {
      return [];
    },
    addEventListener(type, fn) {
      listeners.document.push({ type, fn });
    },
  };

  const localStorage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  };

  const navigator = { onLine };
  const window = {
    location: {
      reload() {
        reloaded += 1;
      },
    },
    alert(msg) {
      alerts.push(msg);
    },
    confirm(msg) {
      confirms.push(msg);
      return confirmResult;
    },
    addEventListener(type, fn) {
      listeners.window.push({ type, fn });
    },
    matchMedia() {
      return { matches: false, addEventListener() {} };
    },
  };

  const fetchCalls = [];
  const fetch = async (url, options) => {
    fetchCalls.push({ url, options });
    if (fetchImpl) return fetchImpl(url, options);
    return {
      ok: true,
      status: 200,
      headers: { get: (h) => (h.toLowerCase() === "content-type" ? "application/json" : "") },
      json: async () => ({ ok: true }),
    };
  };

  class FakeFormData {
    constructor(form) {
      this._entries = form._entries || [];
    }
    entries() {
      return this._entries[Symbol.iterator]();
    }
  }

  const sandbox = {
    document,
    window,
    localStorage,
    navigator,
    fetch,
    FormData: FakeFormData,
    crypto: { randomUUID: () => "uuid-1" },
    Date,
    JSON,
    Array,
    Object,
    Number,
    Math,
    String,
    Boolean,
    console,
    setTimeout,
    clearTimeout,
  };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(appJsSource, sandbox);

  return {
    api: sandbox.__loanOfflineQueue,
    body,
    navigator,
    store,
    alerts,
    confirms,
    fetchCalls,
    getReloads: () => reloaded,
    setConfirmResult: (v) => {
      confirmResult = v;
    },
    dispatchSubmit(form) {
      let prevented = false;
      const event = {
        target: form,
        preventDefault() {
          prevented = true;
        },
      };
      for (const l of listeners.document) {
        if (l.type === "submit") l.fn(event);
      }
      return prevented;
    },
  };
}

test("OFF-02: ítems encolados por usuario A nunca se sincronizan bajo sesión de usuario B", async () => {
  const env = createSandbox({ userId: "user-a", onLine: false });
  const form = {
    dataset: {
      offlineQueue: "payment",
      offlineEndpoint: "/offline/sync/payment",
      offlineTitle: "Abono préstamo #1",
      loanId: "1",
    },
    _entries: [["monto", "150"]],
    resetCalled: false,
    reset() {
      this.resetCalled = true;
    },
    closest(sel) {
      return sel === "form[data-offline-queue]" ? this : null;
    },
  };

  // Usuario A encola sin conexión.
  assert.equal(env.dispatchSubmit(form), true);
  assert.equal(form.resetCalled, true);
  const queued = env.api.readQueue();
  assert.equal(queued.length, 1);
  assert.equal(queued[0].userId, "user-a");

  // Usuario B inicia sesión en el mismo navegador y recupera conexión.
  env.body.dataset.userId = "user-b";
  env.navigator.onLine = true;
  assert.equal(env.api.readOwnQueue().length, 0);
  await env.api.processQueue();
  assert.equal(env.fetchCalls.length, 0, "usuario B nunca debe enviar ítems de usuario A");
  assert.equal(env.api.readQueue().length, 1, "el ítem de usuario A permanece intacto");
  assert.equal(env.getReloads(), 0);

  // Al volver a iniciar sesión usuario A, sí se sincroniza.
  env.body.dataset.userId = "user-a";
  await env.api.processQueue();
  assert.equal(env.fetchCalls.length, 1);
  assert.equal(env.fetchCalls[0].url, "/offline/sync/payment");
  assert.equal(env.api.readQueue().length, 0);
  assert.equal(env.getReloads(), 1);
});

test("OFF-02: ítems heredados sin userId se descartan y páginas sin sesión no sincronizan", async () => {
  const env = createSandbox({ userId: "", onLine: true });
  env.api.writeQueue([
    {
      endpoint: "/offline/sync/loan",
      title: "Heredado",
      payload: { monto: "100" },
      queuedAt: new Date().toISOString(),
    },
    {
      endpoint: "/offline/sync/loan",
      title: "De A",
      payload: { monto: "200" },
      queuedAt: new Date().toISOString(),
      userId: "user-a",
    },
  ]);

  // Sin usuario autenticado (/login) no toca la cola ni dispara fetch.
  await env.api.processQueue();
  assert.equal(env.fetchCalls.length, 0);
  assert.equal(env.api.readQueue().length, 2);

  // Con usuario B autenticado, descarta el heredado sin propietario y preserva el de A.
  env.body.dataset.userId = "user-b";
  await env.api.processQueue();
  assert.equal(env.fetchCalls.length, 0);
  assert.equal(env.api.readQueue().length, 1);
  assert.equal(env.api.readQueue()[0].userId, "user-a");
});

test("OFF-01: 401/403/redirect HTML y 5xx preservan la cola; 4xx avisa y descarta; caducados >7d se descartan", async () => {
  const responses = [
    {
      ok: true,
      status: 200,
      headers: { get: () => "text/html; charset=utf-8" },
      json: async () => ({}),
    },
    {
      ok: false,
      status: 503,
      headers: { get: () => "application/json" },
      json: async () => ({}),
    },
    {
      ok: false,
      status: 422,
      headers: { get: () => "application/json" },
      json: async () => ({ error: "Monto inválido" }),
    },
  ];
  let idx = 0;
  const env = createSandbox({
    userId: "user-a",
    onLine: true,
    fetchImpl: async () => responses[idx++],
  });

  const oldDate = new Date(Date.now() - 8 * 24 * 60 * 60 * 1000).toISOString();
  env.api.writeQueue([
    {
      endpoint: "/offline/sync/payment",
      title: "Caducado",
      payload: {},
      queuedAt: oldDate,
      userId: "user-a",
    },
    {
      endpoint: "/offline/sync/payment",
      title: "Pendiente",
      payload: { monto: "50" },
      queuedAt: new Date().toISOString(),
      userId: "user-a",
    },
  ]);

  // 1) Redirect HTML (sesión expirada): descarta caducado, conserva pendiente, alerta sesión.
  await env.api.processQueue();
  assert.equal(env.api.readQueue().length, 1);
  assert.ok(env.alerts.some((m) => m.includes("caducaron")));
  assert.ok(env.alerts.some((m) => m.includes("sesión expiró")));

  // 2) 503: conserva pendiente.
  await env.api.processQueue();
  assert.equal(env.api.readQueue().length, 1);

  // 3) 422: muestra error del servidor y descarta ítem inválido.
  await env.api.processQueue();
  assert.equal(env.api.readQueue().length, 0);
  assert.ok(env.alerts.some((m) => m.includes("Monto inválido")));
});

test("OFF-02: logout solo descarta la cola del usuario actual", () => {
  const env = createSandbox({ userId: "user-a", onLine: true });
  env.api.writeQueue([
    { endpoint: "/x", title: "A", payload: {}, queuedAt: new Date().toISOString(), userId: "user-a" },
    { endpoint: "/x", title: "B", payload: {}, queuedAt: new Date().toISOString(), userId: "user-b" },
  ]);
  const logoutForm = {
    closest(sel) {
      return sel === 'form[action="/logout"]' ? this : null;
    },
  };
  assert.equal(env.dispatchSubmit(logoutForm), false);
  assert.equal(env.confirms.length, 1);
  assert.equal(env.api.readQueue().length, 1);
  assert.equal(env.api.readQueue()[0].userId, "user-b");
});
