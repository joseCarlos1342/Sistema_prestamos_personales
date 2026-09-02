# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

El usuario principal es un prestamista independiente que administra su propia cartera de clientes, préstamos, cuotas y cobros.

## Product Purpose

El sistema centraliza la gestión de préstamos personales para que el prestamista pueda controlar su cartera, consultar saldos y cuotas, registrar abonos y tomar decisiones con información financiera actualizada.

El éxito del producto consiste en ofrecer una visión confiable y operativa de la cartera desde un solo lugar, reduciendo el trabajo manual y los errores de seguimiento.

## Operating Context

- Gestión diaria de clientes, préstamos, abonos, refinanciamientos y consolidaciones.
- Seguimiento de cuotas, saldos, pagos pendientes y estado de la cartera.
- Consulta de indicadores, alertas y reportes financieros.
- Uso desde navegador de escritorio y dispositivos móviles.

## Capabilities and Constraints

- Aplicación web existente construida con Flask y SQLite.
- El dominio incluye préstamos, pagos, refinanciamientos, consolidaciones y análisis de riesgo.
- La interfaz debe mantenerse en español.
- La autenticación, la auditoría financiera y los respaldos son capacidades sensibles que deben preservarse.
- El sistema debe conservar una experiencia responsive y sus capacidades PWA.
- Las mejoras visuales deben respetar los flujos y datos financieros existentes; no deben inventar cifras, clientes, testimonios ni resultados.

## Brand Commitments

- Comunicación y textos de interfaz en español.
- Seguridad y trazabilidad como parte central de la experiencia.
- Uso móvil y capacidades PWA.

## Evidence on Hand

- README.md: descripción del producto, funcionalidades y arquitectura.
- docs/ARCHITECTURE.md y docs/reference/ARCHITECTURE.md: documentación arquitectónica existente.
- docs/reference/SECURITY.md: documentación de seguridad existente.
- app/: aplicación Flask y lógica de dominio.
- templates/ y static/: interfaz web existente.
- static/manifest.json y static/sw.js: configuración PWA existente.

## Product Principles

1. La cartera debe ser clara, actualizada y accionable.
2. Cada operación financiera debe ser trazable y confiable.
3. La seguridad no debe sacrificarse por velocidad o conveniencia.
4. Las tareas frecuentes deben funcionar bien tanto en escritorio como en móvil.
