# Contratos de datos financieros de los documentos

Los PDF son una vista de presentación: nunca duplican ni alteran reglas
financieras. Toda cifra proviene directamente de `loan-domain` y `loan-app`.

## Fuentes de verdad

| Cálculo | Fuente |
|---|---|
| Capital, interés corriente y mora pendientes | `loan_domain::financial::pending_balance` |
| Planes de amortización (lineal y francés) | `loan_domain::amortization::table` |
| Próximo vencimiento | `loan_domain::dates::next_due_date` |
| Recuperación e intereses cobrados | `StatisticsService::kpis`, `detailed_earnings`, `PaymentRepository` |
| Proyección de liquidez | `CashflowService::project`, `summary`, `weekly_flow` |
| Evaluación de riesgo y puntaje | `RiskService::evaluate_batch`, `risk_counts`, `credit_limit`, `recommendations` |
| Refinanciamiento | `RefinancingService::simulate` + registros de `historial_refinanciamientos` |
| Consolidación | `ConsolidationService::simulate` + registros de `consolidaciones` y `consolidacion_prestamos` |

## Invariantes verificadas

1. **Estado de cuenta y cartera**: `saldo_total = capital_pendiente + interés_corriente + mora`.
2. **Simulación (lineal y francés)**: `total = Σ cuota = Σ capital + Σ interés`, saldo final exacto `$0,00`.
3. **Comprobante de abono**: selecciona el abono exacto (`?abono=N`), valida pertenencia al préstamo (`404` ante manipulación) y reconstruye el saldo histórico a `(fecha, id) <= abono`.
4. **Porcentajes de composición**: normalizados por método del residuo mayor (`format::normalized_percentages`) para sumar exactamente `100,0 %`.
5. **Importes negativos**: formateados como `-$3.350.000,00` (nunca `$-3.350.000,00`).
6. **Actividad financiera (no duplicación)**: los desembolsos de préstamos creados por refinanciamiento o consolidación se excluyen de las salidas de efectivo brutas; en refinanciamientos solo cuenta como salida el `monto_adicional` realmente desembolsado.
7. **Límite de cartera**: paginación en lotes de 500 con máximo explícito de 50.000 obligaciones (error `400` explícito, nunca truncamiento silencioso).
8. **Separación externo vs. interno**: `ClientDocument` no contiene puntaje, categoría de riesgo, límite sugerido, recomendaciones ni notas privadas; el informe interno exige rol de administrador.

## Discrepancia detectada para coordinación con el agente de auditoría

- **Consolidación (`simulate` vs. `execute` con obligaciones en mora)**:
  - Durante la validación de las muestras sintéticas (`16-propuesta-consolidacion.pdf` vs. `17-comprobante-consolidacion.pdf`), se observó que `ConsolidationService::simulate` calcula `total_pending = capital_pending + current_interest` (`$794.568,62` en el fixture), mientras que `ConsolidationService::execute` capitaliza también `late_interest` (`$940.676,86` en el fixture).
  - En cumplimiento de la restricción de no modificar reglas financieras del dominio/servicios durante la tarea de reportes, cada PDF refleja fielmente los valores entregados por su servicio respectivo (`simulate` para la propuesta, `consolidaciones` persistido para el comprobante) y se deja documentado este hallazgo para revisión del auditor financiero.
