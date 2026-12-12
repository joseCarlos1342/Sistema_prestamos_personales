# 08 · Auditoría de rendimiento

**Entorno de medición:** Linux x86_64, Intel Core Ultra 9 275HX (8 vCPU), 15 GiB RAM, rustc 1.100.1, Python 3.14.10, sobre copia aislada de la BD real en `/tmp`. Los binarios `loan-cli`/`loan-web` son release (`lto=thin`, `codegen-units=1`).

## 1. Motor de saldos (Python vs Rust)

| Fuente | Rust | Python | Ratio | Checksum |
|---|---:|---:|---:|---|
| Documentado (`PERFORMANCE.md` 1b) | 0,337 ms | 2,388 ms | 7,1× | Rust ≠ Python (diferencia atribuida a mora) |
| Medición propia (50 iteraciones) | 0,502 ms | 2,652 ms | **5,3×** | **Idéntico** (30273334.60) |
| Medición del auditor financiero | 0,334 ms | 2,290 ms | 6,9× | Idéntico |

**Conclusión:** la ventaja es real y reproducible (≈5–7× según carga de la máquina), y el resultado numérico coincide. **La medición 1b no es reproducible** con el binario actual: hoy los checksums coinciden, por lo que la afirmación "la mora explica la diferencia del checksum" no se sostiene en HEAD (PERF-01). No se generaliza la ganancia a todo el sistema: es el cálculo por lote (consultas + aritmética decimal), no páginas HTTP.

## 2. HTTP, memoria y arranque

| Métrica | Documentado | Medido en esta auditoría | Veredicto |
|---|---:|---:|---|
| Mediana por página | 0,44–1,20 ms | **0,77–1,57 ms** (`/`, `/prestamos`, `/clientes`, `/flujo_caja`, `/calendario`) | Coherente, ligeramente superior |
| p95 | 0,68–1,71 ms | **0,88–2,15 ms** | Coherente |
| Throughput | 2.002 req/s (4 hilos) | No re-medido | Sin verificar |
| RSS en reposo | 15,6 MB | **20,8 MB** (servidor con carga de auditoría) | Documentado por debajo |
| Arranque | 7 ms | No re-medido | Sin verificar |
| Binario `loan-web` | 14 MB | **17,1 MB** (8,1 MB `loan-cli`) | Documentado por debajo |

## 3. Lo no verificado

- p99 y carga sostenida (`oha`/`wrk` varios minutos): **no ejecutado**.
- Comparación HTTP 1:1 con Flask: no ejecutada (el servidor de desarrollo Python no es equivalente; el login exige CSRF).
- Lighthouse / Core Web Vitals: existen `lighthouserc.cjs` y `performance-budgets.json`, pero **no hay evidencia de ejecución** ni resultados registrados.
- Backups/restauración: no cronometrados (el roundtrip funcional sí está verificado en 09).

## 4. Hallazgos

| ID | Sev | Hallazgo | Criterio de aceptación |
|---|---|---|---|
| PERF-01 | P2 | `PERFORMANCE.md` publica una diferencia de checksum atribuida a la mora que no se reproduce en HEAD (hoy son idénticos). Riesgo de que el documento describa un doble conteo ya corregido o una copia distinta de la BD. | Regenerar la medición con el binario actual y dejar una única cifra fechada |
| PERF-02 | P3 | Sin p99, carga sostenida ni Lighthouse; los objetivos LCP ≤ 2,5 s / INP ≤ 200 ms / CLS ≤ 0,1 no tienen medición. | Ejecutar y registrar con contexto de hardware |
| PERF-03 | P4 | Tamaño de binario y RSS documentados por debajo de lo medido. | Actualizar las cifras |

## 5. Dictamen

Rendimiento **parcialmente verificado**: el motor financiero y la latencia HTTP mediana/p95 se reproducen con resultados numéricos idénticos a Python; la ganancia de Rust es real pero variable y acotada al motor. No hay evidencia de carga sostenida, p99 ni presupuestos frontend. No hay cuellos de botella demostrados hoy: la conexión SQLite serializada no aparece como problema con esta carga, pero tampoco se ha sometido a estrés.
