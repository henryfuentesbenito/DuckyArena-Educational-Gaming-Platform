# DuckyArena — Acta consolidada de cierre del hito H2

**Fecha:** 21/12/2026

**Estado:** H2 cerrado técnicamente con aceptación condicionada. Producción no autorizada.

## 1. Objeto y decisión

Se consolida el cierre de P5 (DuckyBank independiente), P6 (identidad compartida) y P7 (integración económica distribuida), conforme a Production Roadmap V2 y las actas individuales. La autorización expresa del responsable del 21/12/2026 comprende la incorporación de P7 a main, el cierre posterior de H2 y el inicio de H3 P8 — QuizArenas. No se amplía dicha autorización.

## 2. Referencias inmutables

| Fase | Etiqueta aprobada | Commit de merge | PR |
|---|---|---|---|
| P5 V2 | `h2-p5-v2-approved` | `ef45d969184bc9d8fa3d4fbec2cf49d2f80a85` | #5 |
| P6 V2 | `h2-p6-v2-approved` | `53135d59d98e9c563d1371e0c47e48dec94028f3` | #6 |
| P7 V2 | `h2-p7-v2-approved` | `4fb4180a6af6e373346bfd95ff622fc2e511df26` | #7 |

P7: etiqueta anotada publicada y verificada mediante `git ls-remote`; objeto `c994880f49964bea166480bd9b3505ada0072902`. Main local y remoto coincidentes, directorio limpio y ascendencia de los commits técnico y documental confirmada. La referencia H1 `h1-v4.5.1-approved` se conserva.

## 3. Entregables y alcance acreditado

- P5: servicio bancario independiente, API autenticada, libro de movimientos, idempotencia, recuperación y ensayo sintético de importación.
- P6: identidad externa estable emisor/subject, proyección local User, OIDC con PKCE/state/nonce, preservación de datos y enlace explícito sin inferencia por correo.
- P7: compras distribuidas persistentes, entrega y compensación controladas, outbox de recompensas, recuperación, autoridad económica persistente, conciliación bidireccional y 18 SKU tácticos.
- H1: núcleo oficial preservado; el banco interno continúa como autoridad por defecto. La modalidad externa permanece restringida al laboratorio autorizado.

## 4. Evidencias definitivas

CI sobre main, commit `4fb4180`: H1 Validation #30 (12 min 11 s) y H2 Bank #16 (41 s), ambos Success. Pull Request #7: H1 #31 y H2 Bank #17, ambos Success. La captura bancaria no permite establecer su número individual de pruebas.

| Motor | Contabilizadas | Superadas | Omitidas | Fallos/errores |
|---|---:|---:|---:|---:|
| SQLite | 1675 | 1659 | 16 | 0 |
| PostgreSQL | 1675 | 1593 | 82 | 0 |
| Total | 3350 | 3252 | 98 | 0 |

Son ejecuciones, no casos únicos; las omisiones no son éxitos. No se suman otras regresiones ni las pruebas Bank sin recuento acreditado.

Evidencias conservadas localmente en `evidence/h2_p7_official_closure/`. CRC de los ZIP recibidos comprobado sin errores y SHA-256 coincidente con la salida local:

| Archivo | SHA-256 |
|---|---|
| `h1-sqlite.zip` | `bf0f4db44503dffceefa68d21dc85d909c07976e696fd2960f1517a727171e55` |
| `h1-postgres.zip` | `9fac4d8db1cc5337dbdc7b3b1fafb161e82df22cc801d5493638e5085b1fa9cb` |

## 5. Condiciones pendientes y prohibiciones

Se mantienen íntegramente las condiciones de las actas individuales, incluso las no repetidas aquí:

- T24 H1: migración histórica compleja no acreditada.
- Identidad y proveedor real NoTodoEsCodigo: contrato, subject estable, alta, recuperación, sesiones, TLS y migración verificada de titulares sin inferencia por correo.
- Corte económico real: congelación, conciliación, copia aislada, restauración coordinada y autorización expresa; nombre de BD no acredita aislamiento. Emisor exclusivo P7.
- Seguridad pública: permisos mínimos, secretos, proxy, cuotas, roles de BD, protección SQL/DDL y borrados directos SQLite, privacidad y autenticación verificable de operadores de recuperación.
- Pruebas conectadas de recuperación y carga con infraestructura definitiva; actualización de acciones Node.js 20 y HSTS W005/W021.
- Contenido definitivo de juegos y verificación de bytes de medios externos de Escape.

No se permite doble escritura, fallback monetario automático después del corte, compensación de entrega incierta, migración de datos reales ni publicación productiva por esta acta. La aceptación de laboratorio no certifica seguridad ni interoperabilidad real.

## 6. Transición autorizada a H3 P8

Partir del código de `h2-p7-v2-approved` y conservar las interfaces H1/H2. Desarrollar QuizArenas conforme al kit P8 y su adenda: autoridad de servidor, preguntas locales verificadas mientras no exista API externa, sesiones y rondas persistentes, efectos tácticos autorizados, consumo y recompensas idempotentes, destino XP capturado y recuperación económica. Q9 autónomo y Q10 externo deben distinguirse. No sustituir la integración real por una simulación presentada como definitiva. P9 Training, P10 Escape y P11–P12 producción permanecen pendientes.

## 7. Registro documental

Actas vinculantes en `docs/production/H2/`:

- `DuckyArena_H2_P5_Informe_Final_y_Acta_de_Cierre.md`
- `DuckyArena_H2_P6_Informe_Final_y_Acta_de_Cierre.md`
- `DuckyArena_H2_P7_Informe_Final_y_Acta_de_Cierre.md`

Esta acta complementa las anteriores y no altera sus condiciones. Su incorporación documental al repositorio queda pendiente al emitirla; no se atribuye un commit futuro ni se mueve ninguna etiqueta existente. No se han ejecutado nuevas pruebas durante su elaboración.

**Resultado:** ocho de trece fases cerradas condicionalmente (61,54 % por recuento de fases, no por esfuerzo ni preparación productiva). Inicio de H3 P8 autorizado tras registrar el cierre consolidado.
