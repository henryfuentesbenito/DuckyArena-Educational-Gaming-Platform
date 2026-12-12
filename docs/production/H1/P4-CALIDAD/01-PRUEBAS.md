# P4 — seguridad, concurrencia y regresión
Ejecutar suite completa en SQLite y PostgreSQL real con conexiones independientes y TransactionTestCase para carreras. No usar mocks para locks. Probar permisos HTTP/WS, CSRF, origen WS, sesión, IDOR, payloads inválidos, XSS, ausencia de secretos y respuestas correctas prematuras. Revisar DEBUG, hosts, cookies secure, TLS, logging sin credenciales. En H1 ejecutar check --deploy sobre settings de producción propuestos, documentar warnings y resolver antes de publicar.
| ID | Escenario | Resultado esperado |
|---|---|---|
| T01 | BD vacía migrate/bootstrap dos veces | mismo catálogo y hash |
| T02 | catálogo incompatible | rollback y diagnóstico |
| T03 | alta simultánea mismo usuario | un perfil/stats/Ducky/wallet |
| T04 | fallo de outfit en alta | rollback local |
| T05 | XP 0→1800 | seis eventos evolución, outfit final |
| T06 | XP replay y payload distinto | sin duplicación; conflicto |
| T07 | 1999/2000 XP | no elegible/elegible |
| T08 | rama A→B→A | XP y reparto conservados |
| T09 | XP tardía a A | solo A cambia |
| T10 | redistribución saldo cero | permitido dentro de presupuesto |
| T11 | cambio época | 45 nuevos +5 libres |
| T12 | 50 libres y máximo 12 | validación atómica |
| T13 | outfit ajeno/futuro | rechazo |
| T14 | replay XP tras outfit manual | no sobrescribe |
| T15 | 24 imágenes | recursos existentes |
| T16 | equipar sin propiedad/slot | rechazo |
| T17 | equipar/desequipar | sin consumo |
| T18 | consumo repetido y simultáneo | una unidad, nunca negativo |
| T19 | dos compras saldo insuficiente | una válida como máximo |
| T20 | fallo grant tras debit H1 | rollback local |
| T21 | usuario A intenta operar B | 403/404 sin efectos |
| T22 | POST sin CSRF / WS origen inválido | rechazo |
| T23 | principal sin devtools | recorrido completo núcleo |
| T24 | migración copia antigua | conserva datos reales |
| T25 | restart | estado persistido |
| T26 | Quiz/Training/Escape rutas existentes | sin regresión respecto baseline |
| T27 | rank cruza varios umbrales | eventos únicos |
| T28 | cambio rama concurrente stale | conflicto, sin ABA |
| T29 | locks XP/stats/outfit simultáneos | consistencia o retry acotado |
| T30 | configuración producción incompleta | no arranca de forma insegura |
H1 gate: todos T01–T30 aplicables verdes, suite previa sin nuevas regresiones, cero defectos críticos/altos abiertos, logs CI, capturas, migración ensayada y acta. No marcar pruebas ejecutadas sin evidencia. Pruebas de API remota, carga y despliegue final se repiten en P11.
