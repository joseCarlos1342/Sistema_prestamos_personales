/* WebAuthn (huella/Face ID/PIN) sin dependencias externas.
 *
 * - Inicio de sesión sin contraseña en /login.
 * - Registro de huellas en /cuenta/huella.
 * - Desbloqueo de la sesión en /bloqueo tras inactividad.
 *
 * El servidor nunca ve la huella: solo la clave pública y la firma del
 * autenticador. Este script se activa por atributos data-* en el HTML.
 */
(() => {
  "use strict";

  const supported = () =>
    Boolean(window.PublicKeyCredential) &&
    Boolean(navigator.credentials) &&
    window.isSecureContext;

  // ---------------------------------------------------------------
  // Conversión base64url <-> ArrayBuffer
  // ---------------------------------------------------------------
  const toBuffer = (value) => {
    const base64 = String(value).replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const raw = atob(padded);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
    return bytes.buffer;
  };

  const toBase64url = (buffer) => {
    const bytes = new Uint8Array(buffer);
    let binary = "";
    for (const byte of bytes) binary += String.fromCharCode(byte);
    return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  };

  // Las opciones que envía webauthn-rs llegan con los binarios en base64url.
  const decodeCreationOptions = (options) => {
    const publicKey = options.publicKey || options;
    publicKey.challenge = toBuffer(publicKey.challenge);
    if (publicKey.user && publicKey.user.id) {
      publicKey.user.id = toBuffer(publicKey.user.id);
    }
    (publicKey.excludeCredentials || []).forEach((credential) => {
      credential.id = toBuffer(credential.id);
    });
    return publicKey;
  };

  const decodeRequestOptions = (options) => {
    const publicKey = options.publicKey || options;
    publicKey.challenge = toBuffer(publicKey.challenge);
    (publicKey.allowCredentials || []).forEach((credential) => {
      credential.id = toBuffer(credential.id);
    });
    return publicKey;
  };

  const encodeRegistration = (credential) => ({
    id: credential.id,
    rawId: toBase64url(credential.rawId),
    type: credential.type,
    response: {
      clientDataJSON: toBase64url(credential.response.clientDataJSON),
      attestationObject: toBase64url(credential.response.attestationObject),
    },
    clientExtensionResults: credential.getClientExtensionResults(),
  });

  const encodeAuthentication = (credential) => ({
    id: credential.id,
    rawId: toBase64url(credential.rawId),
    type: credential.type,
    response: {
      clientDataJSON: toBase64url(credential.response.clientDataJSON),
      authenticatorData: toBase64url(credential.response.authenticatorData),
      signature: toBase64url(credential.response.signature),
      userHandle: credential.response.userHandle
        ? toBase64url(credential.response.userHandle)
        : null,
    },
    clientExtensionResults: credential.getClientExtensionResults(),
  });

  // ---------------------------------------------------------------
  // Utilidades de red y mensajes
  // ---------------------------------------------------------------
  const postJson = async (url, payload) => {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload),
      credentials: "same-origin",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.error || "No se pudo completar la operación.");
      error.status = response.status;
      throw error;
    }
    return data;
  };

  const friendlyError = (error) => {
    if (error && error.name === "NotAllowedError") {
      return "Operación cancelada o tiempo agotado.";
    }
    if (error && error.name === "SecurityError") {
      return "Este navegador exige HTTPS para usar la huella.";
    }
    if (error && error.name === "InvalidStateError") {
      return "Este dispositivo ya está registrado.";
    }
    return (error && error.message) || "No se pudo completar la operación.";
  };

  const setMessage = (element, text) => {
    if (element) element.textContent = text;
  };

  // ---------------------------------------------------------------
  // Registro de huellas (/cuenta/huella)
  // ---------------------------------------------------------------
  document.querySelectorAll("[data-webauthn-register]").forEach((container) => {
    const button = container.querySelector("[data-webauthn-register-button]");
    const message = document.querySelector("[data-webauthn-message]");
    const nameInput = document.getElementById("passkey-name");
    const passwordInput = document.getElementById("passkey-password");
    const unsupported = document.querySelector("[data-webauthn-unsupported]");
    if (!supported()) {
      container.hidden = true;
      if (unsupported) unsupported.hidden = false;
      return;
    }
    if (!button) return;
    button.addEventListener("click", async () => {
      button.disabled = true;
      setMessage(message, "Pide la huella en el diálogo del sistema…");
      try {
        const name = (nameInput && nameInput.value.trim()) || "Huella";
        const password = passwordInput ? passwordInput.value : "";
        const options = await postJson("/cuenta/huella/iniciar", { name, password });
        const credential = await navigator.credentials.create({
          publicKey: decodeCreationOptions(options),
        });
        await postJson("/cuenta/huella/completar", {
          credential: encodeRegistration(credential),
          name,
        });
        window.location.reload();
      } catch (error) {
        setMessage(message, friendlyError(error));
      } finally {
        button.disabled = false;
      }
    });
  });

  // ---------------------------------------------------------------
  // Inicio de sesión (/login) y desbloqueo (/bloqueo)
  // ---------------------------------------------------------------
  document.querySelectorAll("[data-webauthn-unlock]").forEach((container) => {
    const button = container.querySelector("[data-webauthn-unlock-button]");
    const message = document.querySelector("[data-webauthn-message]");
    const unsupported = document.querySelector("[data-webauthn-unsupported]");
    const endpoint = container.hasAttribute("data-login") ? "/login/huella" : "/bloqueo/huella";
    const next = container.dataset.next || "/";
    if (!supported()) {
      container.hidden = true;
      if (unsupported) unsupported.hidden = false;
      return;
    }
    container.hidden = false;
    if (unsupported) unsupported.hidden = true;
    if (!button) return;
    button.addEventListener("click", async () => {
      button.disabled = true;
      setMessage(message, "Esperando tu huella…");
      try {
        const options = await postJson(endpoint + "/iniciar", {});
        const credential = await navigator.credentials.get({
          publicKey: decodeRequestOptions(options),
        });
        const data = await postJson(endpoint + "/completar", {
          credential: encodeAuthentication(credential),
          remember: Boolean(document.querySelector('input[name="remember"]:checked')),
          next,
        });
        window.location.assign(data.redirect || "/");
      } catch (error) {
        setMessage(message, friendlyError(error));
        button.disabled = false;
      }
    });
  });
})();
