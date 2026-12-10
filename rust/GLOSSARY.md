# GLOSSARY — Glosario del dominio

- **Abono**: pago parcial o total de un préstamo. Columnas: `monto`,
  `monto_capital`, `monto_interes`, `monto_interes_extra`, `monto_interes_mora`.
- **Capital pendiente**: monto original − abonos a capital − capital condonado.
- **Interés corriente**: interés devengado por tiempo − interés pagado −
  interés condonado.
- **Interés extra**: excedente de un abono por encima de capital + interés.
- **Mora**: días de atraso desde el próximo vencimiento contractual.
- **Condonación**: perdonar parte de capital o interés registrada en el
  préstamo (`capital_condonado`, `interes_corriente_condonado`).
- **Consolidación**: unir varios préstamos activos en uno nuevo.
- **Refinanciamiento**: reestructurar un préstamo (saldo + capital adicional).
- **Huella de abonos**: fingerprint de los abonos de un préstamo para detectar
  cambios concurrentes.
- **Saldo total**: capital pendiente + interés corriente + mora.
- **Tasa mensual**: fracción decimal mensual (0.03 = 3 %). En formularios se
  escribe en porcentaje y se divide por 100.
- **Período**: días según frecuencia (mensual 30, quincenal 15).
- **Idempotencia**: repetir la misma operación con la misma clave no duplica
  el efecto.
- **TOTP**: código temporal de 6 dígitos (RFC 6238, 30 s).
- **Código de respaldo**: código de un solo uso para acceder sin la app TOTP.
- **Sesión server-side**: registro revocable en BD asociado a un token de
  cookie (solo su hash se persiste).
- **Golden/fixture dorado**: salida del sistema original usada como verdad para
  pruebas diferenciales.
