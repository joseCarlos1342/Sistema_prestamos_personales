# Contratos de datos financieros de los documentos

Los PDF son una vista: no definen reglas. Este documento fija de dónde sale
cada cifra y qué garantías (y límites) tiene.

## Fuente de verdad

| Cálculo | Fuente |
|---|---|
| Capital, interés y mora pendientes | `loan_domain::financial::pending_balance` |
| Capital pendiente | `calculate_capital_pending` |
| Interés corriente | `calculate_interest` |
| Mora | `classified_late` dentro de `pending_balance` |
| Cuotas y calendario del plan | `loan_domain::amortization::table` |
| Próximo vencimiento | `loan_domain::dates::next_due_date` |
| Totales cobrados | `PaymentRepository::recovered_total`, `recovered_capital`, `interest_collected` |
| KPIs del negocio | `StatisticsService::kpis` |
| Ganancias por mes | `StatisticsService::detailed_earnings` |
| Flujo de caja | `CashflowService::project` + `summary` |
| Refinanciamiento | `ConsolidationService`/`RefinancingService` (valores persistidos) |

## Tipos

- `Money`: decimal exacto cuantizado a centavos (`ROUND_HALF_UP`).
- `Rate`: fracción decimal (0,03 = 3 % mensual); se presenta multiplicando por
  100 con dos decimales.
- Fechas `NaiveDate`; se presentan `dd/mm/aaaa` o en español largo.
- Nunca se usa coma flotante para un importe, salvo al leer columnas `REAL`
  heredadas de la base (se convierten por su representación decimal corta).

## Invariantes verificadas

1. `saldo_total = capital_pendiente + interés_corriente + mora` (los campos
   son disjuntos; la mora es parte del interés ya devengado).
2. Simulación: `total = Σ cuota = Σ capital + Σ interés`; la última fila deja
   saldo cero.
3. Estado de cuenta: sin condonaciones, `capital_abonado + capital_pendiente
   = monto_original` (verificado en las muestras: 832.861,91 + 167.138,09 =
   1.000.000,00).
4. Comprobante: el saldo posterior se reconstruye con el mismo motor filtrando
   movimientos por `(fecha, id) <= abono seleccionado` y fecha de corte igual a
   la fecha del abono.
5. Fecha de corte única por documento: todas las consultas usan el mismo
   `today` inyectado por `AppState`, dentro de un único cierre de base de datos
   por documento.

## Decisiones y límites conocidos

- **Préstamos cerrados**: `pending_balance` devuelve cero si el estado no es
  activo. Por eso el estado de cuenta de un préstamo cerrado no reconstruye el
  saldo fila a fila (se muestra `—` con explicación) en lugar de inventarlo.
- **Reversiones**: revertir un abono elimina su fila de `abonos`. No existen
  movimientos reversados visibles: los documentos lo dicen expresamente y no
  fingen un estado que la base no guarda.
- **Identificación del cliente**: el sistema no almacena número de documento.
  No se muestra una "identificación enmascarada" inventada; el documento se
  identifica por nombre y corte.
- **Cargos**: no existen comisiones, seguros ni cargos distintos del interés.
  Los documentos lo declaran; no se inventan.
- **Mora**: se clasifica dentro del interés devengado (sin anatocismo).
- **Flujo de caja**: el saldo inicial depende de la configuración
  (`cashflow_saldo_inicial`); sin configurar puede resultar negativo. Es un
  dato del sistema, no un error del documento, y se presenta con su nota.
- **Refinanciamiento**: la tabla guarda columnas `REAL` heredadas; se
  convierten con la representación decimal corta y se muestran como `$`
  es-CO. La tasa se guarda como fracción.
- **Rendimiento de cartera**: máximo 50.000 obligaciones; por encima se
  devuelve un error explícito, nunca un informe truncado. El recorrido es por
  lotes de 500 con los abonos liberados entre lotes.

## Correcciones aplicadas en esta tarea

1. El comprobante tomaba el **primer abono devuelto** (el más reciente) en vez
   del seleccionado, y mostraba el **saldo actual** como saldo posterior.
   Ahora acepta `?abono=N`, valida que pertenezca al préstamo (404 si no) y
   reconstruye el saldo histórico.
2. El informe de cliente tenía **límite 500** sin paginar: ahora recorre todos
   los préstamos del cliente.
3. El informe de cartera cargaba hasta **1.000.000** de préstamos de una vez:
   ahora procesa por lotes con máximo explícito.
4. El informe de cliente externo exponía **puntaje, riesgo y recomendaciones**
   internas: ahora el modelo externo no las contiene y el interno exige rol de
   administrador.
5. Los PDF pesaban ~670 KB por el perfil ICC incrustado: la conformidad mínima
   los deja en 9–28 KB.

## Discrepancias abiertas para la auditoría

- No se detectaron diferencias entre simulador web, PDF de simulación y tabla
  del dominio: ambos usan `amortization::table` con los mismos parámetros.
- La clasificación de mora y los totales del dashboard dependen de
  `pending_balance`; cualquier cambio de regla del auditor se propagará a todos
  los documentos automáticamente.
