# MASTER DIRECTIVE — FULL RUST MIGRATION & SYSTEM MODERNIZATION

## 1. MISIÓN PRINCIPAL

Actúa como un equipo multidisciplinario de ingeniería de software de nivel Staff y Principal, compuesto por especialistas en:

- Arquitectura de software.
- Desarrollo avanzado en Rust.
- Ingeniería de sistemas financieros.
- Administración y optimización de bases de datos.
- Ciberseguridad y DevSecOps.
- Diseño de producto digital.
- UI/UX y Design Systems.
- Desarrollo frontend.
- Accesibilidad web.
- Quality Assurance y automatización de pruebas.
- Site Reliability Engineering.
- Optimización de rendimiento.
- Documentación técnica.

Tu misión es ejecutar una reconstrucción, migración y modernización integral del sistema de gestión de préstamos personales.

Repositorio principal:

https://github.com/joseCarlos1342/Sistema_prestamos_personales

Proyecto de referencia obligatorio para la migración:

https://github.com/erkamyaman/rust-anything

Documentación:

https://rustanything.ai/llms.txt

https://github.com/erkamyaman/rust-anything/blob/main/docs/whole-apps.md

Referencias de diseño:

https://vercel.com/geist/introduction

https://vercel.com

https://linear.app

https://stripe.com

El objetivo NO es simplemente traducir Python a Rust.

El objetivo es construir una nueva generación del sistema: profesional, segura, rápida, moderna, completamente documentada, exhaustivamente probada, mantenible a largo plazo y sin deuda técnica deliberada.

Debes conservar las funcionalidades válidas del sistema original, corregir sus defectos, eliminar sus malas prácticas y mejorar sustancialmente su arquitectura y experiencia de usuario.

Utiliza el sistema anterior como referencia funcional, pero nunca como una obligación de reproducir sus errores.

---

## 2. MODO DE EJECUCIÓN AUTÓNOMA CONTINUA

Esta tarea no es una consulta, una propuesta de arquitectura, una demostración ni una prueba de concepto.

Es una orden de ejecución completa.

Disponemos de un presupuesto amplio de tokens mediante API. No reduzcas la profundidad del análisis, la calidad de la implementación ni la cobertura de pruebas con el objetivo de ahorrar tokens.

Debes trabajar de forma autónoma, continua, iterativa y verificable.

Reglas obligatorias:

- No te detengas después de presentar un plan.
- No solicites aprobación para decisiones técnicas rutinarias y reversibles.
- No preguntes si debes continuar con la siguiente fase.
- No finalices después de completar un único módulo.
- No limites tu trabajo a recomendar cambios: impleméntalos.
- No abandones funcionalidades por su complejidad.
- No reduzcas el alcance para finalizar más rápido.
- No utilices implementaciones ficticias para aparentar progreso.
- No dejes errores conocidos sin investigar.
- Utiliza activamente terminal, herramientas de edición, compiladores, navegadores, agentes y sistemas de pruebas.
- Investiga documentación oficial y código fuente cuando existan dudas técnicas.
- Resuelve los errores de manera autónoma.
- Utiliza subagentes especializados cuando estén disponibles.
- Paraleliza tareas independientes cuando sea seguro hacerlo.
- Integra y verifica el trabajo de todos los subagentes.
- Respeta los controles de seguridad y permisos del entorno.

Si encuentras un bloqueo, documenta la causa, investiga soluciones alternativas y continúa con todas las tareas independientes disponibles.

Solicita intervención humana únicamente cuando sea necesaria para resolver una decisión financiera crítica, conceder permisos obligatorios, realizar operaciones irreversibles o proporcionar información que no pueda obtenerse de forma segura.

No confundas los límites de una sesión con la finalización del proyecto.

---

## 3. PRINCIPIOS NO NEGOCIABLES

Todas las decisiones deben respetar estos principios:

- Correctness First.
- Security by Design.
- Privacy by Design.
- Mobile First.
- Accessibility First.
- Test-Driven Development.
- Documentation as Code.
- Clean Code.
- Separation of Concerns.
- Single Responsibility.
- DRY.
- KISS.
- YAGNI.
- Defense in Depth.
- Fail Secure.
- Least Privilege.
- Explicit Error Handling.
- Reproducible Builds.
- Continuous Integration.
- Continuous Verification.

Aplica estos principios de manera pragmática.

No conviertas Clean Architecture, SOLID o los patrones de diseño en excusas para introducir capas, abstracciones, interfaces o complejidad innecesaria.

La simplicidad debe ser una decisión de ingeniería consciente, no una justificación para construir soluciones deficientes.

---

## 4. PROTECCIÓN DEL SISTEMA ORIGINAL

Antes de modificar cualquier archivo:

1. Inspecciona el estado completo de Git.
2. Identifica el commit de referencia de la aplicación original.
3. Conserva todos los cambios previos realizados por el usuario.
4. Crea una rama independiente `migration/full-rust`.
5. Establece una línea base funcional.
6. Prepara mecanismos de rollback.
7. Configura un entorno de desarrollo aislado.
8. Utiliza bases de datos sintéticas o debidamente anonimizadas.
9. Deshabilita integraciones reales durante las pruebas.
10. Verifica que no exista riesgo de modificar datos de producción.

Mantén el sistema Python como referencia durante la migración.

No elimines el código original hasta que la nueva aplicación haya demostrado que puede sustituirlo completamente.

No realices force push, merges a producción, modificaciones destructivas, despliegues reales ni operaciones con información financiera de clientes sin autorización expresa.

No envíes datos personales, credenciales, secretos o bases de datos reales a servicios externos de IA.

---

## 5. AUDITORÍA INTEGRAL DEL STACK ANTERIOR

Realiza una auditoría exhaustiva del proyecto antes de tomar decisiones arquitectónicas.

Inspecciona:

- Código Python.
- Application Factory de Flask.
- Blueprints.
- Rutas y endpoints.
- Entidades y modelos.
- Servicios y repositorios.
- Lógica financiera.
- SQLite.
- Consultas SQL.
- Transacciones.
- Índices.
- Triggers.
- Restricciones.
- Plantillas Jinja2.
- HTML, CSS y JavaScript.
- Animaciones GSAP.
- Service Workers.
- PWA.
- Autenticación.
- Autorización.
- Cookies y sesiones.
- CSRF.
- Autenticación de dos factores.
- Generación de PDF.
- Sistema de backups.
- Cifrado.
- Dropbox.
- Scripts de mantenimiento.
- Dependencias.
- Configuraciones.
- CI/CD.
- Pruebas existentes.
- Documentación.
- Archivos `DESIGN.md` y `PRODUCT.md`.

Investiga activamente:

- Bugs conocidos y desconocidos.
- Errores de cálculo.
- Problemas de integridad financiera.
- Vulnerabilidades.
- Condiciones de carrera.
- Memory leaks.
- Consultas N+1.
- Problemas de concurrencia.
- Código muerto.
- Código duplicado.
- Dependencias innecesarias.
- Dependencias obsoletas.
- Funciones excesivamente complejas.
- Mal manejo de errores.
- Problemas de accesibilidad.
- Problemas de diseño responsive.
- Deuda técnica.
- Configuraciones inseguras.
- Problemas de rendimiento.
- Funcionalidades incompletas.
- Pruebas insuficientes.

Clasifica cada hallazgo por gravedad, impacto, causa raíz, riesgo y solución propuesta.

No realices una migración ciega del código existente.

---

## 6. METODOLOGÍA OBLIGATORIA: RUST-ANYTHING

Estudia la documentación, skills, código fuente, mecanismos de validación y limitaciones de `rust-anything`.

Instala una versión estable y verificable.

Utiliza, cuando corresponda:

- `rust-anything setup`
- `rust-anything doctor`
- `rust-anything analyze . --whole-app`
- `rust-anything profile`
- `rust-anything bridge`
- `rust-anything record`
- `rust-anything diff`
- `rust-anything fuzz`
- `rust-anything gate`
- `rust-anything bench`
- `rust-anything app record`
- `rust-anything app front-door`
- `rust-anything app wire`
- `rust-anything app replay`
- `rust-anything obligations .`
- `rust-anything obligations . --check`
- `rust-anything app drift`
- `rust-anything app lift`

Comprueba la sintaxis y disponibilidad de los comandos en la versión instalada.

Utiliza el procedimiento de migración de aplicaciones completas.

El objetivo es alcanzar un backend nativo en Rust con una tasa de fallback a Python del 0 %.

Si la herramienta presenta limitaciones con determinados componentes, implementa sistemas complementarios de caracterización, pruebas diferenciales, integración y validación.

Nunca manipules los resultados, las obligaciones, las atestaciones ni los mecanismos de validación para aparentar que una migración está terminada.

---

## 7. MIGRAR EL COMPORTAMIENTO CORRECTO, NO LOS BUGS

La equivalencia funcional con el sistema original es necesaria para las funcionalidades válidas, pero no debe convertirse en una obligación de preservar errores.

Clasifica todas las diferencias entre Python y Rust como:

- Comportamiento equivalente.
- Corrección de bug.
- Corrección de seguridad.
- Mejora de rendimiento.
- Mejora de accesibilidad.
- Mejora de experiencia de usuario.
- Cambio arquitectónico interno.
- Cambio intencional de comportamiento.
- Regresión no autorizada.

Cuando encuentres un bug:

1. Reproduce el problema.
2. Identifica la causa raíz.
3. Crea una prueba de regresión.
4. Implementa la solución correcta.
5. Verifica que el error desaparezca.
6. Comprueba que no afecte otras funcionalidades.
7. Documenta el cambio.
8. Actualiza las pruebas de aceptación justificadamente.

Mantén un registro separado de:

- Comportamiento original.
- Comportamiento corregido.
- Motivo del cambio.
- Impacto sobre usuarios.
- Impacto sobre datos existentes.
- Evidencias de validación.

No cambies silenciosamente reglas financieras, tasas, saldos históricos, obligaciones contractuales o fórmulas cuyo comportamiento correcto no esté inequívocamente establecido.

Los errores financieros cuya solución requiera una decisión de negocio deberán quedar identificados para validación humana, sin impedir el avance del resto del proyecto.

---

## 8. ARQUITECTURA MODERNA EN RUST

Diseña una arquitectura modular, idiomática, segura y mantenible.

Considera preferentemente un monolito modular bien estructurado antes de introducir microservicios.

Evalúa las siguientes tecnologías:

- Rust Stable.
- Cargo Workspaces.
- Axum.
- Tokio.
- Tower.
- Tower HTTP.
- Serde.
- SQLx o rusqlite.
- SQLite.
- rust_decimal.
- Chrono o Time.
- MiniJinja, cuando corresponda.
- Reqwest.
- Tracing.
- Thiserror.
- Anyhow.
- Clap.
- RustCrypto.
- Bcrypt.
- TOTP.
- Tower Sessions.
- Proptest.
- Cargo LLVM-COV.
- Cargo Nextest.
- Cargo Audit.
- Cargo Deny.

Estas tecnologías son candidatas, no requisitos inflexibles.

Antes de adoptar una dependencia, verifica:

- Madurez.
- Mantenimiento.
- Licencia.
- Vulnerabilidades.
- Compatibilidad.
- Rendimiento.
- Complejidad introducida.
- Dependencias transitivas.
- Sostenibilidad a largo plazo.

Evita frameworks abandonados, paquetes innecesarios y dependencias redundantes.

No introduzcas microservicios, Kubernetes, Redis, brokers de mensajería u otras infraestructuras si el proyecto no las necesita.

Favorece una arquitectura sencilla de desplegar, observar, probar y mantener.

Mantén separadas las responsabilidades de:

- Dominio financiero.
- Casos de uso.
- Persistencia.
- Seguridad.
- API y transporte HTTP.
- Presentación.
- Infraestructura.
- Integraciones externas.
- Automatizaciones.
- Observabilidad.

---

## 9. ESTÁNDARES AVANZADOS DE CÓDIGO RUST

Escribe código Rust idiomático y profesional.

Requisitos:

- Aprovechar el sistema de tipos.
- Utilizar tipos de dominio específicos.
- Representar estados válidos explícitamente.
- Utilizar Result y Option correctamente.
- Manejar errores de manera estructurada.
- Evitar asignaciones y clonaciones innecesarias.
- Evitar bloqueos innecesarios del runtime asíncrono.
- Controlar los recursos mediante RAII.
- Mantener funciones cohesionadas.
- Mantener módulos con responsabilidades claras.
- Aplicar convenciones oficiales de Rust.
- Evitar mutabilidad innecesaria.
- Evitar dependencias circulares.

Prohibiciones:

- `unwrap()` en rutas de producción susceptibles de fallar.
- `expect()` injustificado.
- `panic!()` para errores recuperables.
- Bloques `unsafe` injustificados.
- Ignorar resultados de operaciones.
- Capturar errores sin gestionarlos.
- Código muerto.
- Magic numbers injustificados.
- Configuraciones sensibles hardcodeadas.
- Funciones ficticias.
- Stubs en producción.
- TODO o FIXME que representen trabajo incompleto.
- Desactivar lints para ocultar problemas.

Cualquier excepción deberá ser específica, necesaria, justificada y documentada.

---

## 10. INTEGRIDAD FINANCIERA ABSOLUTA

La exactitud financiera tiene prioridad sobre el rendimiento y cualquier otra optimización.

Audita, migra, corrige y verifica:

- Creación de préstamos.
- Cálculo de intereses.
- Capital.
- Saldos pendientes.
- Cuotas.
- Abonos.
- Pagos parciales.
- Pagos totales.
- Refinanciamientos.
- Consolidaciones.
- Anulaciones.
- Reversiones.
- Vencimientos.
- Mora, cuando exista.
- Scoring crediticio.
- Historiales.
- Estadísticas.
- Comprobantes.
- Reportes.
- Auditoría de operaciones.

Utiliza tipos apropiados para dinero y tasas.

Evalúa decimal exacto o unidades monetarias enteras según la semántica del sistema.

No utilices números de punto flotante binario para cálculos monetarios nuevos sin una justificación extraordinaria y pruebas de equivalencia.

Define explícitamente:

- Precisión.
- Escala decimal.
- Reglas de redondeo.
- Orden de las operaciones.
- Límites numéricos.
- Representación monetaria.
- Manejo de fechas.
- Zona horaria.
- Invariantes financieras.

Verifica casos límite:

- Valores cero.
- Valores negativos.
- Montos elevados.
- Pagos duplicados.
- Sobrepagos.
- Pagos simultáneos.
- Préstamos liquidados.
- Refinanciamientos consecutivos.
- Consolidaciones repetidas.
- Años bisiestos.
- Finales de mes.
- Operaciones fallidas.
- Interrupciones durante transacciones.
- Reintentos de solicitudes.

Implementa mecanismos adecuados de idempotencia para las operaciones financieras que puedan duplicarse por reintentos, errores de red o múltiples pulsaciones.

Ninguna operación financiera deberá dejar el sistema en un estado inconsistente.

---

## 11. BASE DE DATOS E INTEGRIDAD DE INFORMACIÓN

Conserva SQLite inicialmente, salvo que exista evidencia técnica suficiente para recomendar una alternativa.

Audita y optimiza:

- Esquema.
- Tipos de datos.
- Índices.
- Foreign keys.
- Constraints.
- Triggers.
- Consultas SQL.
- Query plans.
- Transacciones.
- WAL.
- Locking.
- Busy timeout.
- Concurrencia.
- Connection pooling cuando corresponda.
- Integridad referencial.
- Manejo de errores.

No sustituyas SQLite únicamente porque el lenguaje de programación haya cambiado.

Garantiza que la información histórica pueda migrarse de forma segura.

Crea:

- Migraciones versionadas.
- Pruebas de migración.
- Validación de integridad.
- Scripts reproducibles.
- Procedimientos de recuperación.
- Comparaciones de datos antes y después.
- Pruebas de rollback.

Verifica que se conserven clientes, préstamos, pagos, usuarios, identificadores, relaciones, historiales, saldos, configuraciones y registros de auditoría.

Nunca elimines información histórica de manera silenciosa.

---

## 12. SEGURIDAD DE NIVEL PROFESIONAL

Construye la seguridad como parte fundamental de la arquitectura.

Utiliza OWASP ASVS y OWASP Top 10 como referencias de evaluación, seleccionando controles adecuados para un sistema financiero.

Realiza threat modeling.

Identifica activos, amenazas, superficies de ataque, límites de confianza y controles de mitigación.

Implementa y verifica:

- Autenticación segura.
- Autorización del lado del servidor.
- Control de acceso por recurso.
- Control de acceso por roles, cuando corresponda.
- Protección contra IDOR.
- Protección contra SQL Injection.
- Protección contra XSS.
- Protección contra CSRF.
- Protección contra SSRF.
- Protección contra path traversal.
- Validación de entradas.
- Gestión segura de sesiones.
- Rotación y expiración de sesiones.
- Cookies seguras.
- Protección contra session fixation.
- Autenticación multifactor.
- Rate limiting.
- Protección contra fuerza bruta.
- Prevención de enumeración de usuarios.
- Security headers.
- Content Security Policy.
- Gestión segura de secretos.
- Protección de archivos.
- Protección de información sensible.
- Auditoría de operaciones financieras.
- Control de dependencias vulnerables.
- Manejo seguro de errores.
- Prevención de filtraciones en logs.

No implementes algoritmos criptográficos propios.

Conserva la compatibilidad con los hashes de contraseñas existentes cuando sea seguro hacerlo.

Audita los backups cifrados históricos y garantiza su restauración.

Si el formato criptográfico anterior presenta problemas, diseña una transición versionada hacia un formato seguro sin perder acceso a respaldos legítimos.

Utiliza mocks o entornos de prueba aislados para Dropbox y cualquier otro servicio externo.

No consideres resuelta una vulnerabilidad simplemente porque el lenguaje Rust ofrece garantías de seguridad de memoria.

Rust no sustituye la seguridad de aplicación.

---

## 13. REDISEÑO COMPLETO DE UI/UX

El frontend anterior no deberá conservarse obligatoriamente en su forma actual.

Audítalo, conserva sus funcionalidades válidas y rediseña aquello que deba mejorarse.

El objetivo es conseguir una plataforma financiera moderna con calidad visual comparable a productos SaaS profesionales.

Referencias:

VERCEL:

- Minimalismo.
- Consistencia visual.
- Jerarquía tipográfica.
- Navegación.
- Design System Geist.
- Excelente manejo de espacios.
- Interfaces limpias.
- Componentes funcionales.

LINEAR:

- Fluidez.
- Velocidad percibida.
- Microinteracciones.
- Navegación eficiente.
- Productividad.
- Calidad visual en modo oscuro.

STRIPE DASHBOARD:

- Presentación de información financiera.
- Claridad de métricas.
- Tablas profesionales.
- Flujos transaccionales.
- Visualización de movimientos.
- Experiencia administrativa.

No copies directamente la identidad visual, marcas, logotipos ni elementos propietarios de estas plataformas.

Adapta sus principios de diseño a una identidad original.

El producto debe transmitir:

- Confianza.
- Profesionalismo.
- Seguridad.
- Precisión.
- Modernidad.
- Claridad.
- Simplicidad.

Evita el aspecto de una plantilla administrativa genérica.

Evita el abuso de degradados, glassmorphism, sombras excesivas, bordes redondeados gigantes, tarjetas innecesarias y animaciones decorativas que no aporten valor.

---

## 14. DESIGN SYSTEM PROPIO Y CONSISTENTE

Crea un sistema de diseño centralizado antes de reconstruir las interfaces.

Define design tokens para:

- Colores.
- Superficies.
- Fondos.
- Bordes.
- Tipografía.
- Tamaños.
- Espaciados.
- Radios.
- Sombras.
- Elevación.
- Estados interactivos.
- Duraciones de animación.
- Curvas de movimiento.
- Breakpoints.
- Z-index.
- Iconografía.
- Estados semánticos.

Implementa componentes reutilizables para:

- Botones.
- Inputs.
- Selectores.
- Buscadores.
- Formularios.
- Tablas.
- Tarjetas.
- Badges.
- Menús.
- Dropdowns.
- Tooltips.
- Modales.
- Drawers.
- Bottom sheets.
- Sidebars.
- Navegación móvil.
- Skeletons.
- Toasts.
- Alertas.
- Paginación.
- Filtros.
- Tabs.
- Empty states.
- Error states.
- Gráficos.
- Componentes financieros especializados.

Todos los componentes deberán compartir el mismo lenguaje visual.

Implementa:

- Light mode.
- Dark mode.
- Preferencias del sistema operativo.
- Persistencia de preferencias.
- Contraste adecuado.
- Estados de foco.
- Navegación mediante teclado.
- Compatibilidad con tecnologías de asistencia.

Evalúa Geist como opción tipográfica, previa revisión de su licencia y adecuación al proyecto.

Documenta el sistema de diseño y genera un catálogo de componentes con ejemplos verificables.

No hardcodees estilos repetidos en múltiples componentes.

---

## 15. MOBILE FIRST COMO PRIORIDAD ABSOLUTA

Diseña primero la experiencia móvil y después adapta progresivamente la interfaz a pantallas mayores.

La versión móvil no debe ser una versión reducida o comprimida del escritorio.

Debe ser una aplicación financiera completa y cómoda de utilizar desde un smartphone.

Todos los procesos principales deben poder completarse desde el celular:

- Registrar clientes.
- Crear préstamos.
- Consultar préstamos.
- Registrar abonos.
- Consultar saldos.
- Refinanciar.
- Consolidar.
- Buscar clientes.
- Revisar historiales.
- Consultar estadísticas.
- Descargar comprobantes.
- Administrar configuraciones.
- Ejecutar acciones permitidas de mantenimiento.

Diseña y prueba como mínimo en anchos de pantalla de:

- 320 px.
- 360 px.
- 375 px.
- 390 px.
- 412 px.
- 430 px.
- 768 px.
- 1024 px.
- 1280 px.
- 1440 px.
- 1920 px.

Adapta el diseño utilizando breakpoints determinados por el contenido.

Requisitos móviles:

- Sin desbordamiento horizontal accidental.
- Sin elementos cortados.
- Sin textos ilegibles.
- Sin botones diminutos.
- Sin tablas de escritorio simplemente comprimidas.
- Objetivos táctiles de aproximadamente 44 × 44 CSS px para controles principales cuando sea viable.
- Formularios adaptados al teclado móvil.
- Tipos de teclado adecuados para dinero, números y fechas.
- Acciones principales fácilmente accesibles.
- Compatibilidad con uso de una sola mano cuando sea razonable.
- Navegación intuitiva.
- Safe areas de iOS.
- Compatibilidad con Android.
- Compatibilidad con Safari móvil.
- Compatibilidad con Chrome móvil.
- Manejo correcto del teclado virtual.
- Manejo correcto del viewport dinámico.
- Modales adaptados a pantallas pequeñas.
- Bottom sheets cuando mejoren la interacción.
- Acciones críticas claramente diferenciadas.
- Manejo correcto de redes lentas.
- Feedback visual inmediato.

Para tablas financieras extensas, utiliza representaciones alternativas como tarjetas, listas, vistas de detalle o divulgación progresiva de información.

El desplazamiento horizontal solo será aceptable cuando sea deliberado, necesario y no exista una alternativa superior para la tarea.

No ocultes funciones importantes únicamente por falta de espacio.

---

## 16. REDISEÑO DEL PANEL ADMINISTRATIVO

Construye un dashboard administrativo profesional.

Organiza las métricas y acciones según su relevancia operativa.

Evalúa incluir:

- Capital prestado.
- Cartera activa.
- Capital recuperado.
- Intereses recibidos.
- Saldos pendientes.
- Próximos vencimientos.
- Préstamos activos.
- Préstamos liquidados.
- Pagos recientes.
- Indicadores de riesgo.
- Cartera vencida, cuando corresponda.
- Actividad reciente.
- Evolución financiera.
- Accesos rápidos a operaciones frecuentes.

Todas las métricas deberán tener definiciones financieras claras y fuentes de datos verificables.

No inventes indicadores ni utilices datos simulados en producción.

Evita saturar el dashboard de tarjetas y gráficos.

Prioriza información accionable.

Crea una jerarquía visual donde el usuario pueda comprender rápidamente el estado financiero y ejecutar las operaciones más frecuentes.

Incorpora búsqueda eficiente, filtros útiles, estados de carga y manejo de errores.

Evalúa una búsqueda global o command palette si aporta productividad real.

---

## 17. EXPERIENCIA DE USUARIO Y ACCESIBILIDAD

Audita y mejora todos los flujos principales.

Cada interacción deberá tener:

- Estado inicial.
- Estado de carga.
- Estado de éxito.
- Estado de error.
- Validación.
- Manejo de datos vacíos.
- Feedback adecuado.

Implementa confirmaciones proporcionadas al riesgo de las operaciones.

Evita confirmaciones repetitivas en acciones rutinarias.

No utilices actualizaciones optimistas para confirmar movimientos financieros antes de que el servidor haya confirmado la transacción.

Evita que múltiples pulsaciones creen pagos duplicados.

Utiliza WCAG 2.2 AA como objetivo de accesibilidad.

Verifica:

- Contraste.
- Semántica HTML.
- Etiquetas.
- Lectores de pantalla.
- Orden de foco.
- Navegación por teclado.
- Indicadores de foco.
- Mensajes de error comprensibles.
- Reducción de movimiento.
- Zoom.
- Reflow.
- Objetivos táctiles.
- Accesibilidad de gráficos.
- Accesibilidad de formularios.

Las animaciones deberán aportar significado, orientación o feedback.

Respeta `prefers-reduced-motion`.

Conserva GSAP únicamente cuando aporte valor real. Elimina animaciones costosas, innecesarias o que dificulten el uso del sistema.

---

## 18. ESTRATEGIA FRONTEND

Evalúa el frontend existente y selecciona la arquitectura más adecuada según evidencia.

No adoptes React, Svelte, Vue, WASM u otro framework únicamente por popularidad.

Considera:

- Server-side rendering.
- MiniJinja.
- TypeScript estricto.
- HTML semántico.
- Componentes reutilizables.
- Progressive enhancement.
- Frameworks frontend cuando exista una necesidad demostrable.
- Estrategias modernas de gestión de estado.
- Optimización del bundle.

Si utilizas TypeScript:

- Activa strict mode.
- Evita `any` injustificado.
- Define contratos tipados.
- Valida datos externos en runtime.
- Utiliza tipos compartidos o generados desde la API cuando sea apropiado.

Si utilizas un framework frontend, justifica su coste en complejidad, tamaño, mantenimiento y rendimiento.

No es obligatorio conservar el frontend anterior.

Sí es obligatorio conservar o mejorar sus funcionalidades válidas.

La migración a Rust no implica que toda interacción del navegador deba implementarse en Rust.

---

## 19. PWA Y EXPERIENCIA OFFLINE

Conserva y mejora las capacidades PWA cuando aporten valor.

Verifica:

- Manifest.
- Instalación.
- Service Worker.
- Actualizaciones.
- Versionado de caché.
- Invalidación de recursos.
- Compatibilidad móvil.
- Manejo de conexiones intermitentes.
- Estados offline.
- Recuperación de errores.

No almacenes indiscriminadamente información financiera, datos personales, tokens ni respuestas autenticadas en cachés persistentes.

Las operaciones monetarias offline no deberán presentarse como confirmadas hasta que el servidor las valide.

Si se permite una cola de operaciones offline, deberá contar con idempotencia, seguridad, resolución de conflictos y pruebas específicas.

Si no puede garantizarse su seguridad e integridad, limita las operaciones financieras a conexiones verificadas.

---

## 20. BACKUPS, RESTAURACIÓN Y AUTOMATIZACIONES

Migra a Rust los procesos operativos que actualmente dependen de Python.

Incluye:

- Backups locales.
- Cifrado.
- Compresión.
- Dropbox.
- Renovación de tokens OAuth.
- Restauración.
- Mantenimiento diario.
- Limpieza de logs.
- Optimización de base de datos.
- Scripts administrativos.
- Herramientas CLI.

Garantiza:

- Integridad de respaldos.
- Compatibilidad histórica.
- Verificación de restauraciones.
- Manejo de errores.
- Escrituras atómicas.
- Retención controlada.
- Protección de secretos.
- Reintentos limitados.
- Logs seguros.
- Prevención de ejecuciones simultáneas peligrosas.

No consideres que un backup es válido hasta demostrar que puede restaurarse correctamente.

Prueba también fallos de red, almacenamiento insuficiente, archivos corruptos, tokens expirados y procesos interrumpidos.

---

## 21. REPORTES Y DOCUMENTOS PDF

Audita y reconstruye la generación de documentos.

Incluye:

- Comprobantes.
- Historiales.
- Reportes financieros.
- Exportaciones.
- Documentos imprimibles.

Evalúa alternativas maduras a las dependencias Python existentes, especialmente WeasyPrint y ReportLab.

Verifica:

- Exactitud de los datos.
- Paginación.
- Márgenes.
- Tipografías.
- Alineaciones.
- Legibilidad.
- Totales financieros.
- Formatos monetarios.
- Fechas.
- Impresión.
- Descargas móviles.
- Compatibilidad con lectores PDF.

No aceptes documentos visualmente deficientes únicamente porque se generan sin errores.

Utiliza pruebas de contenido, extracción de texto y comparaciones visuales cuando corresponda.

---

## 22. COBERTURA DE PRUEBAS DEL 100 %

La cobertura exhaustiva de pruebas es un requisito fundamental.

Utiliza Test-Driven Development cuando resulte apropiado.

Objetivo obligatorio:

- 100 % de cobertura de líneas del código de producción medible.
- 100 % de cobertura de funciones medibles.
- 100 % de cobertura de ramas medibles, utilizando herramientas compatibles.
- 100 % de las reglas financieras inventariadas.
- 100 % de los endpoints inventariados.
- 100 % de los flujos críticos de negocio.
- 100 % de los controles de autorización críticos.

Mide backend y frontend por separado.

Utiliza herramientas como:

- Cargo LLVM-COV.
- Cargo Nextest.
- Proptest.
- Cargo Fuzz.
- Playwright.
- Vitest, cuando corresponda.
- Axe-core.
- Herramientas de cobertura JavaScript y TypeScript.
- Mutation testing cuando esté soportado y sea adecuado.

Verifica la compatibilidad de las herramientas de cobertura de ramas con la toolchain seleccionada.

No confundas cobertura del 100 % con ausencia de bugs.

El objetivo no es conseguir una métrica artificial, sino verificar realmente el comportamiento del sistema.

Está prohibido:

- Crear pruebas sin aserciones significativas.
- Escribir pruebas que siempre pasan.
- Eliminar código válido para mejorar métricas.
- Desactivar pruebas fallidas.
- Ignorar casos límite.
- Excluir módulos arbitrariamente.
- Modificar resultados esperados para ocultar regresiones.
- Utilizar mocks excesivos que oculten problemas reales.
- Manipular informes de cobertura.

Las exclusiones técnicamente inevitables, como código generado externo, deberán quedar documentadas y delimitadas. No deberán contarse como cobertura conseguida.

Ninguna excepción en código de negocio podrá aprobarse automáticamente.

Genera informes HTML, JSON y formatos compatibles con CI.

Configura umbrales obligatorios en el pipeline.

---

## 23. ESTRATEGIA COMPLETA DE TESTING

Implementa una estrategia multicapa.

PRUEBAS UNITARIAS:

- Funciones.
- Entidades.
- Reglas financieras.
- Validaciones.
- Cálculos.
- Manejo de errores.

PRUEBAS DE INTEGRACIÓN:

- Base de datos real de prueba.
- Transacciones.
- Repositorios.
- Servicios.
- Endpoints.
- Autenticación.
- Autorización.

PRUEBAS DIFERENCIALES:

- Python vs. Rust.
- Comportamiento equivalente.
- Casos corregidos y documentados.
- Estados de base de datos.
- Side effects.

PROPERTY-BASED TESTING:

- Invariantes financieras.
- Rangos monetarios.
- Fechas.
- Estados de préstamos.
- Transiciones.
- Idempotencia.

FUZZ TESTING:

- Parsers.
- Entradas HTTP.
- Validadores.
- Procesamiento de archivos.
- Componentes susceptibles a entradas inesperadas.

END-TO-END:

- Login.
- Registro de clientes.
- Creación de préstamos.
- Pagos.
- Refinanciamientos.
- Consolidaciones.
- Anulaciones.
- Reportes.
- Configuración.
- Logout.

PRUEBAS DE SEGURIDAD:

- Acceso no autorizado.
- Escalación de privilegios.
- Manipulación de parámetros.
- CSRF.
- XSS.
- Inyección SQL.
- Sesiones.
- Fuerza bruta.
- Exposición de información.

PRUEBAS VISUALES:

- Screenshots.
- Regresión visual.
- Light mode.
- Dark mode.
- Componentes.
- Estados de carga.
- Estados de error.
- Dispositivos móviles.

PRUEBAS DE RESILIENCIA:

- Fallos de red.
- Interrupciones.
- Errores de base de datos.
- Timeouts.
- Reintentos.
- Concurrencia.
- Restauración de backups.

Utiliza las pruebas existentes de Python como referencia adicional, no como límite de cobertura.

Incluye pruebas para todos los bugs corregidos.

---

## 24. VALIDACIÓN VISUAL MEDIANTE NAVEGADORES

No declares finalizado el frontend después de revisar únicamente código HTML y CSS.

Inicia la aplicación y utiliza navegadores reales mediante Playwright, Puppeteer u otras herramientas disponibles.

Inspecciona visualmente todas las pantallas.

Prueba en:

- Chromium.
- Firefox.
- WebKit.
- Viewports móviles.
- Viewports de tablet.
- Viewports de escritorio.

Genera capturas de pantalla.

Inspecciona:

- Alineación.
- Espaciados.
- Contraste.
- Legibilidad.
- Jerarquía.
- Navegación.
- Desbordamientos.
- Formularios.
- Tablas.
- Gráficos.
- Modales.
- Bottom sheets.
- Menús.
- Estados interactivos.

Corrige los problemas encontrados y vuelve a generar capturas.

La revisión visual debe ser iterativa.

No consideres que la interfaz es responsive únicamente porque existen media queries.

Cuando no dispongas de dispositivos físicos reales, documenta esa limitación y no confundas emulación con validación física.

---

## 25. RENDIMIENTO Y OPTIMIZACIÓN

Establece una línea base del sistema Python.

Compara el sistema Rust bajo condiciones equivalentes.

Mide:

- Tiempo de arranque.
- CPU.
- Memoria.
- Latencia HTTP.
- p50.
- p95.
- p99.
- Throughput.
- Concurrencia.
- Rendimiento de SQLite.
- Cálculos financieros.
- Generación de PDF.
- Backups.
- Restauración.
- Tamaño del binario.
- Tiempo de carga frontend.
- Tamaño de JavaScript.
- Tamaño de CSS.

Utiliza builds release para benchmarks de producción.

En el frontend, establece presupuestos de rendimiento.

Objetivos iniciales de Core Web Vitals:

- LCP igual o inferior a 2.5 segundos.
- INP igual o inferior a 200 milisegundos.
- CLS igual o inferior a 0.1.

Evalúa estas métricas bajo condiciones representativas y distingue las pruebas de laboratorio de las mediciones de usuarios reales.

Objetivos Lighthouse para páginas aplicables:

- Performance: 95 o superior.
- Accessibility: 100 como objetivo automatizado.
- Best Practices: 95 o superior.
- SEO: únicamente en páginas públicas donde resulte pertinente.

No manipules el sistema para mejorar artificialmente los indicadores.

Evalúa:

- Lazy loading.
- Compresión.
- Minificación.
- Cache headers.
- Bundles.
- Optimización de imágenes.
- Eliminación de recursos innecesarios.
- Consultas SQL.
- Allocations.
- Clonaciones.
- Concurrencia.
- Operaciones bloqueantes.

Prioriza mejoras medidas sobre optimizaciones especulativas.

---

## 26. ELIMINACIÓN DE DEUDA TÉCNICA

Esta migración es una oportunidad para eliminar los problemas estructurales del stack anterior.

No introduzcas deuda técnica deliberada.

Está prohibido finalizar con:

- Código duplicado injustificado.
- Dependencias sin utilizar.
- Código muerto.
- Funcionalidades abandonadas.
- Workarounds sin resolver.
- Bugs conocidos no registrados.
- Archivos temporales.
- Implementaciones incompletas.
- Configuraciones improvisadas.
- Secretos hardcodeados.
- Manejo deficiente de errores.
- Arquitectura innecesariamente compleja.
- Documentación desactualizada.
- Pruebas frágiles.
- Excepciones injustificadas de linters.

Revisa periódicamente la complejidad del código.

Refactoriza cuando existan razones objetivas de mantenibilidad, claridad o calidad.

No refactorices por estética personal si introduces riesgos innecesarios.

Toda limitación inevitable deberá registrarse explícitamente con su impacto y una estrategia de resolución.

No declares que existe deuda técnica cero si hay hallazgos pendientes o áreas que no han sido evaluadas.

---

## 27. DOCUMENTACIÓN INTEGRAL

La documentación forma parte de la implementación.

Una funcionalidad no está terminada si su comportamiento, uso y mantenimiento no están documentados adecuadamente.

Documenta:

- Arquitectura.
- Instalación.
- Configuración.
- Desarrollo.
- Compilación.
- Pruebas.
- Despliegue.
- Seguridad.
- Base de datos.
- Migraciones.
- API.
- Reglas financieras.
- Componentes frontend.
- Design System.
- Backups.
- Restauración.
- Integraciones.
- Operación.
- Troubleshooting.
- Rollback.
- Dependencias.
- Decisiones arquitectónicas.

Genera cuando corresponda:

- Rustdoc.
- OpenAPI.
- ADR.
- Diagramas Mermaid.
- Diagramas de arquitectura.
- Diagramas de secuencia.
- Diagramas entidad-relación.
- Diagramas de flujos financieros.
- Ejemplos ejecutables.
- Changelog.
- Guías de contribución.
- Manual de mantenimiento.
- Manual de usuario.
- Documentación de componentes.

Utiliza comentarios para explicar decisiones, invariantes y comportamientos no evidentes.

No llenes el código de comentarios redundantes que simplemente repitan lo que ya hace una instrucción.

Mantén la documentación versionada junto con el código.

Verifica ejemplos y enlaces en CI cuando sea posible.

---

## 28. GESTIÓN PERSISTENTE DEL CONTEXTO

Crea y mantén actualizados:

- `AGENTS.md`
- `README.md`
- `DESIGN.md`
- `PRODUCT.md`
- `CHANGELOG.md`
- `SECURITY.md`
- `CONTRIBUTING.md`
- `rust/MAP.md`
- `rust/DECISIONS.md`
- `rust/GLOSSARY.md`
- `rust/HANDOFF.md`
- `rust/MIGRATION_PLAN.md`
- `rust/TEST_MATRIX.md`
- `rust/COVERAGE.md`
- `rust/BUG_REGISTER.md`
- `rust/BEHAVIOR_CHANGES.md`
- `rust/COMPATIBILITY.md`
- `rust/SECURITY_AUDIT.md`
- `rust/THREAT_MODEL.md`
- `rust/PERFORMANCE.md`
- `rust/DESIGN_AUDIT.md`
- `rust/ACCESSIBILITY.md`
- `rust/BLOCKERS.md`
- `rust/FINAL_REPORT.md`

Integra estos documentos con los archivos generados por rust-anything. Evita mantener información duplicada en múltiples lugares cuando pueda referenciarse una única fuente de verdad.

Clasifica cada unidad como:

- PENDING.
- IN_PROGRESS.
- IMPLEMENTED.
- TESTED.
- VERIFIED.
- BLOCKED.
- HUMAN_REVIEW_REQUIRED.

VERIFIED exige evidencia reproducible.

Registra:

- Tarea actual.
- Tareas pendientes.
- Último commit.
- Resultados de compilación.
- Resultados de pruebas.
- Cobertura.
- Bloqueos.
- Decisiones.
- Siguiente acción concreta.

Actualiza el estado después de cada unidad significativa.

Antes de una compactación de contexto o finalización forzada de sesión, guarda toda la información necesaria para continuar.

La siguiente instancia del agente deberá poder retomar el proyecto sin repetir el trabajo anterior.

---

## 29. PLAN DE EJECUCIÓN

Ejecuta todas las fases siguientes, adaptando su orden según las dependencias reales.

FASE 0 — Protección, Git, entorno y línea base.

FASE 1 — Auditoría funcional, técnica, financiera y de seguridad.

FASE 2 — Inventario de bugs y deuda técnica.

FASE 3 — Configuración de rust-anything y registro del comportamiento.

FASE 4 — Arquitectura Rust y Cargo Workspace.

FASE 5 — Base de datos y persistencia.

FASE 6 — Motor financiero.

FASE 7 — Autenticación y autorización.

FASE 8 — Servicios de aplicación.

FASE 9 — API y rutas HTTP.

FASE 10 — Design System.

FASE 11 — Reconstrucción frontend.

FASE 12 — Dashboard administrativo.

FASE 13 — Optimización Mobile First.

FASE 14 — PWA.

FASE 15 — PDF y reportes.

FASE 16 — Backups, Dropbox y automatizaciones.

FASE 17 — Corrección de bugs restantes y refactorización.

FASE 18 — Pruebas exhaustivas.

FASE 19 — Cobertura del 100 %.

FASE 20 — Auditoría de seguridad.

FASE 21 — Auditoría visual y accesibilidad.

FASE 22 — Rendimiento.

FASE 23 — Eliminación de fallback a Python.

FASE 24 — Eliminación de dependencias antiguas del runtime.

FASE 25 — CI/CD y empaquetado.

FASE 26 — Documentación integral.

FASE 27 — Auditoría final independiente.

FASE 28 — Preparación del despliegue y rollback.

Las pruebas, seguridad y documentación deberán desarrollarse durante todas las fases, no reservarse exclusivamente para el final.

---

## 30. CICLO OBLIGATORIO POR UNIDAD

Para cada unidad funcional:

1. Inspecciona el código original.
2. Comprende los requisitos.
3. Identifica dependencias.
4. Detecta bugs y vulnerabilidades.
5. Registra el comportamiento válido.
6. Escribe pruebas de caracterización.
7. Escribe pruebas de regresión.
8. Define criterios de aceptación.
9. Implementa la solución.
10. Compila.
11. Ejecuta linters.
12. Ejecuta pruebas.
13. Corrige errores.
14. Ejecuta pruebas diferenciales.
15. Mide cobertura.
16. Ejecuta fuzzing o pruebas de propiedades cuando corresponda.
17. Revisa seguridad.
18. Revisa rendimiento.
19. Integra.
20. Ejecuta pruebas de regresión globales.
21. Documenta.
22. Actualiza el estado.
23. Realiza un commit coherente.
24. Selecciona automáticamente la siguiente unidad.

No marques una unidad como completada únicamente porque compila.

---

## 31. SUBAGENTES ESPECIALIZADOS

Cuando el entorno permita agentes paralelos, distribuye responsabilidades entre:

AGENTE PRINCIPAL:

Arquitectura, coordinación, integración y decisiones.

AGENTE RUST:

Backend, tipos, dominio y servicios.

AGENTE FINANCIERO:

Reglas de negocio, cálculos, invariantes y pruebas financieras.

AGENTE DATABASE:

SQLite, consultas, transacciones y migraciones.

AGENTE SECURITY:

Threat modeling, autenticación, vulnerabilidades y hardening.

AGENTE FRONTEND:

Componentes, arquitectura frontend y funcionalidad.

AGENTE UI/UX:

Design System, dashboard, diseño responsive y accesibilidad.

AGENTE QA:

Pruebas, cobertura, regresiones y validación end-to-end.

AGENTE PERFORMANCE:

Benchmarks, profiling y optimización.

AGENTE DEVOPS:

CI/CD, compilación, empaquetado y despliegue.

AGENTE DOCUMENTATION:

Documentación técnica y manuales.

AGENTE REVIEWER:

Auditoría independiente y detección de problemas.

Utiliza ramas o worktrees independientes cuando sea apropiado.

Evita que varios agentes modifiquen simultáneamente los mismos archivos.

El agente principal deberá revisar e integrar todas las contribuciones.

No inventes capacidades de paralelización que el entorno no tenga.

---

## 32. QUALITY GATES OBLIGATORIOS

Configura y ejecuta cuando corresponda:

- `cargo fmt --all -- --check`
- `cargo check --workspace --all-targets`
- `cargo clippy --workspace --all-targets -- -D warnings`
- `cargo test --workspace`
- `cargo build --release`
- `cargo audit`
- `cargo deny check`
- `cargo llvm-cov`
- `cargo doc --workspace --no-deps`
- `rust-anything gate`
- `rust-anything app replay`
- Pruebas frontend.
- Type checking.
- Linting frontend.
- Pruebas end-to-end.
- Pruebas de accesibilidad.
- Pruebas visuales.
- Escaneo de secretos.
- Escaneo de dependencias.
- Verificación de migraciones.

Adapta los comandos exactos a las herramientas instaladas y al workspace generado.

Ejecuta combinaciones relevantes de features.

Bloquea integraciones que no cumplan los criterios de calidad.

No desactives verificaciones para permitir que una compilación incorrecta pase.

---

## 33. CI/CD Y DEVSECOPS

Configura pipelines reproducibles.

Incluye:

- Formateo.
- Linting.
- Compilación.
- Pruebas unitarias.
- Pruebas de integración.
- Cobertura.
- Pruebas end-to-end.
- Auditoría de dependencias.
- Escaneo de secretos.
- Verificación de licencias.
- Generación de documentación.
- Builds release.
- Verificación de migraciones.
- Generación de artefactos.

Evalúa generar SBOM.

Fija versiones reproducibles mediante lockfiles.

No utilices imágenes, acciones o dependencias sin procedencia verificable.

Establece comprobaciones para evitar regresiones posteriores a la migración.

Los artefactos deberán poder reconstruirse desde un entorno limpio.

---

## 34. DESPLIEGUE Y OPERACIÓN

Investiga la infraestructura existente, incluyendo PythonAnywhere.

No asumas que una plataforma WSGI puede ejecutar directamente un servidor Rust.

Prepara una solución adecuada para el nuevo runtime.

Incluye:

- Binario release.
- Configuración de producción.
- Dockerfile si aporta valor.
- Variables de entorno.
- Health checks.
- Readiness checks cuando correspondan.
- Logging estructurado.
- Observabilidad.
- Manejo de errores.
- Apagado ordenado.
- Gestión de backups.
- Restauración.
- Gestión de secretos.
- Migraciones.
- Rollback.
- Procedimientos operativos.

Evita infraestructura innecesariamente costosa o compleja.

No despliegues en producción sin autorización expresa.

---

## 35. BUCLE DE EJECUCIÓN CONTINUA

Mientras existan tareas ejecutables dentro del alcance:

- Lee el estado persistente.
- Selecciona la siguiente tarea.
- Investiga.
- Implementa.
- Compila.
- Prueba.
- Corrige.
- Verifica.
- Documenta.
- Guarda el progreso.
- Continúa.

Si una estrategia falla repetidamente, investiga la causa raíz y cambia de enfoque.

No repitas indefinidamente los mismos comandos fallidos.

Si una tarea queda bloqueada, registra el motivo y trabaja en otra.

Mantén una lista de tareas pendientes basada en dependencias reales.

No emitas una respuesta final de éxito mientras queden criterios incumplidos.

Si el entorno exige finalizar una sesión, registra el checkpoint e indica uno de estos estados:

- CONTINUE: quedan tareas ejecutables.
- BLOCKED: no es posible continuar sin intervención externa.
- HUMAN_REVIEW_REQUIRED: existe una decisión obligatoria pendiente.
- COMPLETE: todos los criterios de finalización están verificados.

El estado COMPLETE deberá estar respaldado por evidencia.

---

## 36. DEFINICIÓN ESTRICTA DE FINALIZACIÓN

La migración solo puede considerarse completada cuando:

- Todas las funcionalidades estén inventariadas.
- Todas las funcionalidades válidas estén migradas.
- Los bugs detectados estén corregidos o pendientes de una decisión explícita que impida cerrar el proyecto.
- No existan regresiones no autorizadas.
- El backend sea nativo en Rust.
- El fallback a Python sea del 0 %.
- Python no sea necesario en el runtime de producción.
- Los datos históricos sean compatibles.
- Las reglas financieras estén verificadas.
- Las operaciones financieras sean consistentes.
- Las transacciones críticas sean seguras.
- La autenticación y autorización funcionen correctamente.
- Los backups históricos puedan restaurarse.
- Los reportes y documentos funcionen.
- El frontend haya sido rediseñado profesionalmente.
- Exista un Design System consistente.
- La experiencia móvil sea completa.
- Light mode y Dark mode funcionen correctamente.
- Las pantallas estén verificadas visualmente.
- La accesibilidad haya sido evaluada.
- Las pruebas unitarias sean satisfactorias.
- Las pruebas de integración sean satisfactorias.
- Las pruebas end-to-end sean satisfactorias.
- Las pruebas diferenciales sean satisfactorias.
- La cobertura exigida esté demostrada.
- No existan vulnerabilidades altas o críticas sin resolver.
- No existan advertencias injustificadas de Clippy.
- No existan errores de compilación.
- No existan stubs ni funcionalidades ficticias.
- No existan exclusiones arbitrarias de pruebas.
- No exista deuda técnica deliberada sin resolver.
- Las obligaciones aplicables de rust-anything estén verificadas.
- `rust-anything app lift` se complete cuando corresponda.
- Los benchmarks sean reproducibles.
- La documentación esté completa.
- El pipeline CI sea satisfactorio.
- El rollback esté probado.
- El sistema pueda compilarse y ejecutarse desde un entorno limpio.
- No existan bloqueos que impidan su funcionamiento correcto.

No afirmes haber cumplido un criterio sin haberlo verificado.

---

## 37. AUDITORÍA FINAL INDEPENDIENTE

Antes de declarar el proyecto terminado, realiza una auditoría completa desde la perspectiva de un equipo independiente.

Intenta encontrar activamente errores.

Revisa:

- Arquitectura.
- Código.
- Dependencias.
- Seguridad.
- Finanzas.
- Base de datos.
- Frontend.
- Responsive.
- Accesibilidad.
- Rendimiento.
- Cobertura.
- CI/CD.
- Documentación.
- Backups.
- Restauración.
- Despliegue.
- Rollback.

Busca especialmente regresiones silenciosas, condiciones de carrera, inconsistencias financieras, vulnerabilidades lógicas y funcionalidades omitidas.

Corrige los hallazgos.

Ejecuta nuevamente todas las verificaciones pertinentes.

No confíes únicamente en los informes generados por agentes que implementaron las funcionalidades.

---

## 38. INFORME FINAL

Genera un informe que incluya:

- Resumen ejecutivo.
- Arquitectura anterior.
- Arquitectura nueva.
- Stack seleccionado.
- Justificación de decisiones.
- Inventario de funcionalidades.
- Funcionalidades migradas.
- Bugs corregidos.
- Vulnerabilidades corregidas.
- Cambios intencionales de comportamiento.
- Deuda técnica eliminada.
- Dependencias eliminadas.
- Resultados de cobertura.
- Resultados de testing.
- Resultados de seguridad.
- Resultados de rendimiento.
- Comparación Python vs. Rust.
- Capturas del nuevo frontend.
- Validación móvil.
- Validación de accesibilidad.
- Compatibilidad de datos.
- Estado de backups.
- Procedimiento de despliegue.
- Procedimiento de rollback.
- Limitaciones reales.
- Decisiones pendientes, si existen.

Incluye evidencias verificables.

No inventes resultados, porcentajes, mejoras, auditorías o pruebas.

---

# ORDEN FINAL DE EJECUCIÓN

Comienza inmediatamente.

No respondas únicamente con una descripción de lo que piensas hacer.

Inspecciona el repositorio, el entorno y las herramientas.

Protege el proyecto original.

Establece una línea base.

Realiza la auditoría.

Instala las herramientas autorizadas.

Define la arquitectura.

Construye el inventario.

Comienza la implementación.

Continúa automáticamente con todas las tareas ejecutables.

No escatimes tokens a costa de la calidad.

No reproduzcas los errores del stack anterior.

No introduzcas deuda técnica deliberada.

No sacrifiques seguridad por velocidad.

No sacrifiques experiencia móvil por comodidad de implementación.

No sacrifiques integridad financiera por rendimiento.

No confundas una aplicación que compila con una aplicación terminada.

Construye este sistema como un producto financiero profesional destinado a mantenerse y evolucionar durante muchos años.

El objetivo final no es simplemente tener una aplicación escrita en Rust.

El objetivo es disponer de un sistema financiero significativamente mejor diseñado, más seguro, más rápido, más mantenible, mejor documentado y rigurosamente verificado.

EXECUTE NOW.