//! Validación de imágenes, análisis IA de comprobantes (Gemini Vision),
//! cruces antifraude deterministas en servidor y notificaciones push OneSignal.

use base64::Engine as _;
use chrono::NaiveDate;
use loan_domain::money::Money;
use loan_storage::proof_repo::AiProofAnalysis;
use rust_decimal::Decimal;
use serde::Deserialize;
use serde_json::json;
use sha2::{Digest, Sha256};

/// Tamaño máximo aceptado por comprobante (5 MiB).
pub const MAX_PROOF_BYTES: usize = 5 * 1024 * 1024;

/// Valida los magic bytes de la imagen (nunca confía en `Content-Type` ni
/// extensión). Devuelve `(mime, extension)` si es JPEG, PNG o WebP válido.
pub fn detect_image_type(bytes: &[u8]) -> Option<(&'static str, &'static str)> {
    if bytes.len() < 12 || bytes.len() > MAX_PROOF_BYTES {
        return None;
    }
    // JPEG: FF D8 FF
    if bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF {
        return Some(("image/jpeg", "jpg"));
    }
    // PNG: 89 50 4E 47 0D 0A 1A 0A
    if bytes.starts_with(&[0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A]) {
        return Some(("image/png", "png"));
    }
    // WebP: RIFF .... WEBP
    if &bytes[0..4] == b"RIFF" && &bytes[8..12] == b"WEBP" {
        return Some(("image/webp", "webp"));
    }
    None
}

/// Hash SHA-256 en hexadecimal minúscula para detectar capturas duplicadas.
pub fn sha256_hex(bytes: &[u8]) -> String {
    hex::encode(Sha256::digest(bytes))
}

/// Resultado estructurado devuelto por el modelo de visión.
#[derive(Debug, Clone, Deserialize)]
pub struct VisionExtraction {
    #[serde(default)]
    pub es_comprobante_valido: bool,
    #[serde(default)]
    pub confianza_0_100: i64,
    #[serde(default)]
    pub banco_o_app: String,
    #[serde(default)]
    pub monto: Option<serde_json::Value>,
    #[serde(default)]
    pub fecha: Option<String>,
    #[serde(default)]
    pub referencia: String,
    #[serde(default)]
    pub remitente: String,
    #[serde(default)]
    pub destinatario: String,
    #[serde(default)]
    pub posible_edicion: bool,
    #[serde(default)]
    pub alertas: Vec<String>,
    #[serde(default)]
    pub resumen: String,
}

/// Contexto determinista del servidor para cruzar lo que leyó la IA.
#[derive(Debug, Clone)]
pub struct CrossCheckContext<'a> {
    pub declared_amount: Money,
    pub declared_date: NaiveDate,
    pub client_phone: Option<&'a str>,
    pub expected_recipient: Option<&'a str>,
    pub duplicate_hash_proof_id: Option<i64>,
    pub duplicate_ref_proof_id: Option<i64>,
}

/// Extrae el objeto JSON aunque el modelo haya envuelto la respuesta en ```json.
pub fn parse_vision_json(raw: &str) -> Result<VisionExtraction, String> {
    let trimmed = raw.trim();
    let stripped = trimmed
        .strip_prefix("```json")
        .or_else(|| trimmed.strip_prefix("```"))
        .unwrap_or(trimmed)
        .trim();
    let stripped = stripped.strip_suffix("```").unwrap_or(stripped).trim();
    let json_slice = match (stripped.find('{'), stripped.rfind('}')) {
        (Some(start), Some(end)) if end >= start => &stripped[start..=end],
        _ => stripped,
    };
    serde_json::from_str::<VisionExtraction>(json_slice)
        .map_err(|err| format!("JSON de visión inválido: {err}"))
}

/// Convierte un monto JSON (`150000`, `150000.0`, `"$150.000"`, `"150,000.00"`) a `Money`.
pub fn parse_vision_amount(value: Option<&serde_json::Value>) -> Option<Money> {
    let value = value?;
    if let Some(num) = value.as_f64()
        && num.is_finite()
        && num > 0.0
    {
        return Decimal::try_from(num).ok().map(Money::new);
    }
    if let Some(num) = value.as_i64()
        && num > 0
    {
        return Some(Money::new(Decimal::from(num)));
    }
    let raw = value.as_str()?.trim();
    if raw.is_empty() {
        return None;
    }
    let cleaned = raw
        .replace(['$', ' ', 'C', 'O', 'P', 'c', 'o', 'p'], "")
        .trim()
        .to_string();
    // Convención colombiana sin coma decimal: "150.000" o "1.500.000" → miles.
    let normalized = if cleaned.contains('.') && !cleaned.contains(',') {
        let parts: Vec<&str> = cleaned.split('.').collect();
        let all_thousand_groups = parts.len() >= 2
            && parts[0].len() <= 3
            && parts[1..]
                .iter()
                .all(|p| p.len() == 3 && p.chars().all(|c| c.is_ascii_digit()));
        if all_thousand_groups {
            cleaned.replace('.', "")
        } else {
            cleaned
        }
    } else {
        cleaned
    };
    loan_app::format::parse_amount(&normalized)
        .filter(|d| *d > Decimal::ZERO)
        .map(Money::new)
}

/// Ejecuta los cruces antifraude deterministas sobre la salida de visión IA.
pub fn cross_check_extraction(
    ext: &VisionExtraction,
    ctx: &CrossCheckContext<'_>,
) -> AiProofAnalysis {
    let mut alerts: Vec<String> = ext
        .alertas
        .iter()
        .map(|a| a.trim().to_string())
        .filter(|a| !a.is_empty())
        .collect();
    let mut critical_reject = false;
    let mut warning_flag = false;

    if let Some(dup_id) = ctx.duplicate_hash_proof_id {
        alerts.push(format!(
            "ALERTA: Esta misma imagen ya fue subida en el comprobante #{dup_id}."
        ));
        critical_reject = true;
    }
    if let Some(dup_ref_id) = ctx.duplicate_ref_proof_id {
        alerts.push(format!(
            "ALERTA: La referencia bancaria ya existe en el comprobante #{dup_ref_id}."
        ));
        critical_reject = true;
    }
    if ext.posible_edicion {
        alerts.push(
            "ALERTA: La IA detectó posibles signos de edición o manipulación en la captura.".into(),
        );
        critical_reject = true;
    }
    if !ext.es_comprobante_valido {
        alerts.push(
            "ALERTA: La imagen no parece un comprobante de transferencia bancaria exitoso.".into(),
        );
        critical_reject = true;
    }

    let ai_amount = parse_vision_amount(ext.monto.as_ref());
    if let Some(found) = ai_amount {
        let diff = (found.value() - ctx.declared_amount.value()).abs();
        if diff > Decimal::from(100) {
            alerts.push(format!(
                "ALERTA: Monto en la imagen (${}) no coincide con lo declarado (${}).",
                found, ctx.declared_amount
            ));
            warning_flag = true;
        }
    } else {
        alerts.push("Aviso: No se pudo leer el monto exacto en la captura.".into());
        warning_flag = true;
    }

    let ai_date = ext
        .fecha
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
        .map(String::from);
    if let Some(ref found_date) = ai_date
        && let Ok(parsed_date) = NaiveDate::parse_from_str(found_date, "%Y-%m-%d")
        && parsed_date != ctx.declared_date
    {
        alerts.push(format!(
            "Aviso: Fecha del comprobante ({parsed_date}) distinta a la declarada ({}).",
            ctx.declared_date
        ));
        warning_flag = true;
    }

    // Cruce opcional con cuenta/nombre destinatario esperado (`EXPECTED_RECIPIENT`).
    if let Some(expected) = ctx
        .expected_recipient
        .map(str::trim)
        .filter(|v| !v.is_empty())
        && !ext.destinatario.trim().is_empty()
        && !recipient_matches(expected, &ext.destinatario)
    {
        alerts.push(format!(
            "ALERTA: El destinatario leído («{}») no coincide con tu cuenta configurada.",
            ext.destinatario.trim()
        ));
        warning_flag = true;
    }

    // Cruce informativo con el celular del cliente (últimos 4 dígitos).
    let mut summary = ext.resumen.trim().to_string();
    if let Some(phone) = ctx.client_phone {
        let digits: String = phone.chars().filter(|c| c.is_ascii_digit()).collect();
        if digits.len() >= 4 {
            let last4 = &digits[digits.len() - 4..];
            if ext.remitente.contains(last4) {
                if !summary.is_empty() {
                    summary.push(' ');
                }
                summary.push_str(&format!("(Remitente coincide con celular ••••{last4})."));
            }
        }
    }

    let confidence = ext.confianza_0_100.clamp(0, 100);
    let status = if critical_reject {
        "rechazado_ia"
    } else if warning_flag || confidence < 75 || !alerts.is_empty() {
        "dudoso"
    } else {
        "verificado"
    };

    AiProofAnalysis {
        status: status.to_string(),
        confidence: Some(confidence),
        amount: ai_amount,
        date: ai_date,
        bank: ext.banco_o_app.trim().chars().take(80).collect(),
        reference: ext.referencia.trim().chars().take(80).collect(),
        sender: ext.remitente.trim().chars().take(120).collect(),
        recipient: ext.destinatario.trim().chars().take(120).collect(),
        summary: summary.chars().take(400).collect(),
        alerts,
    }
}

/// Comprueba si el destinatario extraído coincide con el configurado (por dígitos
/// de cuenta/celular o por palabras normalizadas del nombre).
fn recipient_matches(expected: &str, found: &str) -> bool {
    let exp_digits: String = expected.chars().filter(|c| c.is_ascii_digit()).collect();
    let found_digits: String = found.chars().filter(|c| c.is_ascii_digit()).collect();
    if exp_digits.len() >= 4 && found_digits.len() >= 4 {
        let tail = &exp_digits[exp_digits.len() - 4..];
        if found_digits.ends_with(tail) || found_digits.contains(tail) {
            return true;
        }
    }
    let exp_norm = loan_domain::normalization::normalize_string(expected);
    let found_norm = loan_domain::normalization::normalize_string(found);
    let tokens: Vec<&str> = exp_norm
        .split_whitespace()
        .filter(|t| t.len() >= 3)
        .collect();
    !tokens.is_empty() && tokens.iter().any(|t| found_norm.contains(t))
}

/// Envía una captura al proveedor de visión configurado (OpenAI-compatible como
/// SubQ `subq-savant-1.5` cuando `api_base` es `Some`, o Google Gemini nativo
/// cuando `api_base` es `None`) y devuelve el JSON estructurado.
#[allow(clippy::too_many_arguments)]
pub async fn analyze_receipt(
    api_key: &str,
    api_base: Option<&str>,
    model: &str,
    mime: &str,
    image_bytes: &[u8],
    declared_amount: Money,
    declared_date: NaiveDate,
    today: NaiveDate,
    channel: &str,
) -> Result<VisionExtraction, String> {
    let encoded = base64::engine::general_purpose::STANDARD.encode(image_bytes);
    let prompt = format!(
        "Eres un analista antifraude experto en comprobantes bancarios de Colombia \
         (Nequi, Daviplata, Bancolombia, Transfiya, PSE, Bre-B, Davivienda, Nu, Banco de Bogotá).\n\
         Fecha actual del servidor: {today}.\n\
         El cliente declara haber pagado ${declared_amount} COP el {declared_date} por canal «{channel}».\n\
         Inspecciona la imagen con rigor forense:\n\
         1. Verifica si es un comprobante real de pago EXITOSO/ENVIADO/RECIBIDO (no pendiente, no rechazado, no borrador ni imagen sin interfaz bancaria).\n\
         2. Revisa signos reales de edición (fuentes distintas en el monto, números desalineados, parches de color, hora inconsistente).\n\
         3. Extrae monto numérico exacto en pesos colombianos (sin puntos de miles; ej. 150000 para $150.000,00), fecha en YYYY-MM-DD, banco/app, número de referencia/comprobante, remitente y destinatario (deja \"\" si un campo no aparece en pantalla).\n\
         4. Deja \"alertas\" vacío [] si el comprobante se ve legítimo y sin anomalías reales; agrega alertas SOLO ante señales concretas de fraude, edición o estado no exitoso.\n\
         Responde ÚNICAMENTE con un objeto JSON válido (sin texto adicional) con estas claves exactas:\n\
         {{\"es_comprobante_valido\": boolean, \"confianza_0_100\": integer, \"banco_o_app\": string, \
           \"monto\": number|null, \"fecha\": \"YYYY-MM-DD\"|null, \"referencia\": string, \
           \"remitente\": string, \"destinatario\": string, \"posible_edicion\": boolean, \
           \"alertas\": [string], \"resumen\": string}}"
    );

    let client = reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(90))
        .build()
        .map_err(|e| format!("no se pudo crear cliente HTTP: {e}"))?;

    let text = if let Some(base) = api_base {
        let url = format!("{}/chat/completions", base.trim_end_matches('/'));
        let data_url = format!("data:{mime};base64,{encoded}");
        // Omitimos `temperature`: los modelos de razonamiento como `subq-savant-1.5`
        // rechazan valores distintos de 1; `reasoning.effort = "low"` mantiene
        // precisión forense reduciendo la latencia de ~80s a ~15-20s.
        let payload = json!({
            "model": model,
            "reasoning": { "effort": "low" },
            "messages": [{
                "role": "user",
                "content": [
                    { "type": "text", "text": prompt },
                    { "type": "image_url", "image_url": { "url": data_url } }
                ]
            }]
        });
        let resp = client
            .post(&url)
            .header("Authorization", format!("Bearer {api_key}"))
            .json(&payload)
            .send()
            .await
            .map_err(|e| format!("error de red llamando al proveedor de visión: {e}"))?;
        if !resp.status().is_success() {
            let code = resp.status();
            return Err(format!("el proveedor de visión respondió HTTP {code}"));
        }
        let body: serde_json::Value = resp
            .json()
            .await
            .map_err(|e| format!("respuesta JSON ilegible del proveedor de visión: {e}"))?;
        body["choices"][0]["message"]["content"]
            .as_str()
            .map(String::from)
            .ok_or_else(|| "el proveedor de visión no devolvió texto en la respuesta".to_string())?
    } else {
        let url = format!(
            "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        );
        let payload = json!({
            "contents": [{
                "parts": [
                    { "text": prompt },
                    { "inline_data": { "mime_type": mime, "data": encoded } }
                ]
            }],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json"
            }
        });
        let resp = client
            .post(&url)
            .json(&payload)
            .send()
            .await
            .map_err(|e| format!("error de red llamando a Gemini: {e}"))?;
        if !resp.status().is_success() {
            let code = resp.status();
            return Err(format!("Gemini respondió HTTP {code}"));
        }
        let body: serde_json::Value = resp
            .json()
            .await
            .map_err(|e| format!("respuesta JSON ilegible de Gemini: {e}"))?;
        body["candidates"][0]["content"]["parts"][0]["text"]
            .as_str()
            .map(String::from)
            .ok_or_else(|| "Gemini no devolvió texto en la respuesta".to_string())?
    };

    parse_vision_json(&text)
}

/// Envía una notificación push no bloqueante al administrador vía OneSignal.
pub fn spawn_admin_push(
    app_id: Option<String>,
    rest_api_key: Option<String>,
    heading: String,
    message: String,
    target_url: String,
) {
    let (Some(app_id), Some(api_key)) = (app_id, rest_api_key) else {
        return;
    };
    tokio::spawn(async move {
        let client = reqwest::Client::builder()
            .timeout(std::time::Duration::from_secs(10))
            .build();
        let Ok(client) = client else { return };
        let payload = json!({
            "app_id": app_id,
            "target_channel": "push",
            "filters": [{ "field": "tag", "key": "role", "relation": "!=", "value": "client" }],
            "headings": { "es": heading, "en": heading },
            "contents": { "es": message, "en": message },
            "url": target_url,
        });
        let result = client
            .post("https://api.onesignal.com/notifications")
            .header("Authorization", format!("Key {api_key}"))
            .json(&payload)
            .send()
            .await;
        if let Err(err) = result {
            tracing::warn!(%err, target_url, "no se pudo enviar push OneSignal al admin");
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn detects_magic_bytes_and_rejects_spoofed_files() {
        let png = [
            0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A, 0, 0, 0, 13, b'I',
        ];
        assert_eq!(detect_image_type(&png), Some(("image/png", "png")));

        let jpg = [0xFF, 0xD8, 0xFF, 0xE0, 0, 16, b'J', b'F', b'I', b'F', 0, 1];
        assert_eq!(detect_image_type(&jpg), Some(("image/jpeg", "jpg")));

        let webp = b"RIFF\x24\x00\x00\x00WEBPVP8 ";
        assert_eq!(detect_image_type(webp), Some(("image/webp", "webp")));

        assert_eq!(detect_image_type(b"<html>not an image</html>"), None);
        assert_eq!(detect_image_type(b"short"), None);
    }

    #[test]
    fn parses_fenced_vision_json_and_runs_fraud_cross_checks() {
        let raw = "```json\n{\
            \"es_comprobante_valido\": true,\
            \"confianza_0_100\": 94,\
            \"banco_o_app\": \"Nequi\",\
            \"monto\": 150000,\
            \"fecha\": \"2026-12-20\",\
            \"referencia\": \"M99887766\",\
            \"remitente\": \"3001112233\",\
            \"destinatario\": \"Jose Perez 3109998877\",\
            \"posible_edicion\": false,\
            \"alertas\": [],\
            \"resumen\": \"Transferencia Nequi exitosa.\"\
        }\n```";
        let ext = parse_vision_json(raw).unwrap();

        // Caso limpio: verificado y con cruce de teléfono positivo.
        let clean = cross_check_extraction(
            &ext,
            &CrossCheckContext {
                declared_amount: Money::parse("150000").unwrap(),
                declared_date: NaiveDate::from_ymd_opt(2026, 12, 20).unwrap(),
                client_phone: Some("+573001112233"),
                expected_recipient: Some("3109998877"),
                duplicate_hash_proof_id: None,
                duplicate_ref_proof_id: None,
            },
        );
        assert_eq!(clean.status, "verificado");
        assert!(clean.alerts.is_empty());
        assert!(clean.summary.contains("2233"));

        // Caso con monto distinto y destinatario incorrecto -> dudoso.
        let mismatch = cross_check_extraction(
            &ext,
            &CrossCheckContext {
                declared_amount: Money::parse("250000").unwrap(),
                declared_date: NaiveDate::from_ymd_opt(2026, 12, 20).unwrap(),
                client_phone: None,
                expected_recipient: Some("3200000000"),
                duplicate_hash_proof_id: None,
                duplicate_ref_proof_id: None,
            },
        );
        assert_eq!(mismatch.status, "dudoso");
        assert!(mismatch.alerts.iter().any(|a| a.contains("Monto")));
        assert!(mismatch.alerts.iter().any(|a| a.contains("destinatario")));

        // Caso con hash duplicado -> rechazado_ia.
        let dup = cross_check_extraction(
            &ext,
            &CrossCheckContext {
                declared_amount: Money::parse("150000").unwrap(),
                declared_date: NaiveDate::from_ymd_opt(2026, 12, 20).unwrap(),
                client_phone: None,
                expected_recipient: None,
                duplicate_hash_proof_id: Some(7),
                duplicate_ref_proof_id: None,
            },
        );
        assert_eq!(dup.status, "rechazado_ia");
        assert!(dup.alerts.iter().any(|a| a.contains("#7")));
    }
}
