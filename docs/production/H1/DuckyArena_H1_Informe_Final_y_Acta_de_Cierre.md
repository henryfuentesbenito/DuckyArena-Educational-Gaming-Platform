# DuckyArena — Informe final y acta de cierre H1

**Versión funcional:** V4.5.1 · **Fecha de aceptación:** 20/12/2026  
**Estado:** aprobado de manera condicionada · **H2:** desarrollo autorizado  
**Referencia técnica inmutable:** `9a7f61b282ead5f874b1a085728e6a5b9ba9d8a2`

## 1. Resumen ejecutivo

Se cierra H1 (P0–P4) para instalaciones nuevas y bases oficiales compatibles. La evaluación acumulada acredita 29 de los 30 escenarios de aceptación; T24 queda parcialmente acreditado y expresamente exceptuado para migraciones legacy complejas. Esta excepción no convierte T24 en una prueba superada. La regresión final en main terminó sin fallos ni errores en ambos motores. No se autoriza publicación pública, corte de economía externa ni migración de datos reales incompatibles.

## 2. Alcance y arquitectura

| Dominio | Responsabilidad consolidada en H1 |
|---|---|
| Users | Cuenta local, autenticación, permisos y onboarding obligatorio |
| Ecomotor | Progresión, estadísticas, especializaciones, eventos XP y reglas de recompensa |
| Duckies | Avatar, outfits, inventario, equipamiento, entrega y consumo autorizado |
| Bank | Wallet y ledger local; única autoridad de DuckyCoins durante H1 |
| Shop | Catálogo, compras y entrega atómica local |
| Integrations | Coordinación de servicios dentro de la misma base de datos |
| Portal | Interfaz del núcleo y acceso a los juegos existentes |

Django con SQLite para desarrollo y PostgreSQL real para validación. La atomicidad local no se extrapola a servicios HTTP distribuidos. El catálogo oficial se instala explícitamente, con control de versión y hash; no depende del contenido demo. La integración definitiva de los motores de juego, identidad global y Bank externo queda fuera de H1.

## 3. Funcionalidades y reglas consolidadas

- Siete épocas: Prehistoria, Grecia, Roma, Medieval, Renacimiento, Revolución Industrial y Siglo XX. Umbrales XP: 0, 300, 600, 900, 1200, 1500 y 1800. 21 niveles, cada 100 XP, sin octava época.
- Especialización disponible desde 2000 XP históricos y última época. GAMER, DEVELOPER, CIBER, SISTEMAS y DATA_IA; una activa, progreso independiente, cambio gratuito y conservación del XP histórico. Rangos Junior 100, Middle 500, Senior 1500, Maestro 3000 XP de rama.
- Estadísticas históricas: 45 puntos base por época y 5 redistribuibles; en especialización 50 redistribuibles con máximo 12 por atributo y reparto independiente por rama. Sin efectos de combate oficiales en H1.
- Ducky masculino o femenino, 7 outfits históricos y 5 especializados, 24 variantes y 12 fondos. Antes de especializarse, outfit de época actual; después, históricos desbloqueados o el de la rama activa. No se venden ni consumen outfits de progresión.
- Seis ranuras tácticas progresivas; las referencias genéricas ATTACK/DEFENSE del catálogo no son ranuras adicionales equipables. Seis objetos tácticos, tres niveles y 18 ofertas. Inventario, equipar/desequipar sin consumo y consumo autorizado e idempotente.
- Wallet, ledger, compras y entrega local atómica, protección frente a saldo negativo y duplicados. Eventos de recompensa y destino XP capturado; no se certifica aquí la integración final de todos los juegos.
- Portal, registro, login, onboarding, perfil, evolución, especialización, vestuario, museo, inventario, tienda, wallet e historial. Rutas existentes de Quiz, Training y Escape preservadas; contenido Training no publicado puede responder 503 de forma prevista.

## 4. Historial y referencia Git

| Hito | Resultado |
|---|---|
| V1–V3.2 | Catálogo oficial, inicialización, progresión y coordinación local |
| V4.1–V4.1.6 | Rangos, cambio versionado, recompensas, captura de destino XP y auditorías |
| V4.2–V4.2.1 | Avatar, recursos, equipamiento y desequipamiento |
| V4.3–V4.3.2 | Bootstrap, readiness, copias y migración legacy protegida |
| V4.4.1–V4.4.5 | PostgreSQL, restricciones, concurrencia, seguridad y regresión |
| V4.5 | Candidata y procedimiento de aceptación |
| V4.5.1 | Snapshot histórico de respuesta XP, migración 0016 y pruebas finales |

PR #1 CI: `37354f6`; PR #2 estabilización XP: `795a7db`; PR #3 aceptación final: `9a7f61b`. Commit de pruebas adicionales: `d023053`. La integración final añadió únicamente `apps/ecomotor/test_h1_final_acceptance.py`. La referencia técnica no cambia por posteriores commits exclusivamente documentales.

## 5. Matriz de aceptación T01–T30

A = acreditado en la evaluación acumulada dentro del alcance H1; P = parcial. La matriz sintetiza revisión previa, pruebas automatizadas y comprobaciones manuales; no implica una auditoría independiente exhaustiva de todas las combinaciones posibles.

| ID | Escenario | Estado | Evidencia resumida |
|---|---|---|---|
| T01 | Bootstrap repetido | A | test_apply_twice_and_check; CI |
| T02 | Catálogo incompatible | A | test_incompatible_slot_rolls_back |
| T03 | Alta simultánea | A | test_concurrent_onboarding |
| T04 | Fallo outfit en alta | A | test_t04_outfit_failure_rolls_back |
| T05 | XP 0→1800 | A | test_xp_replay; recorrido manual |
| T06 | Replay XP y conflicto | A | test_same_key_different_amount_is_conflict_without_writes; snapshot V4.5.1 |
| T07 | Límite 1999/2000 | A | test_official_specialization_boundary; manual |
| T08 | Rama A→B→A | A | test_t08_independent_branch_allocations_and_xp |
| T09 | XP tardía a rama original | A | test_late_xp_goes_to_explicit_branch |
| T10 | Redistribución saldo cero | A | test_official_redistribution_after_spending_all_points |
| T11 | Reinicio por época | A | test_xp_and_stats; evolución manual |
| T12 | Presupuesto 50, máximo 12 | A | test_t12_invalid_allocations_leave_state_unchanged |
| T13 | Outfit ajeno/futuro | A | test_cannot_choose_other_specialization_outfit; test_future_historical_outfit_is_locked |
| T14 | Replay XP conserva outfit | A | test_t14_xp_replay_preserves_manual_outfit |
| T15 | 24 imágenes | A | audit_duckies_catalog; CI |
| T16 | Propiedad y ranura | A | test_cannot_equip_other_users_item; rechazo manual ranura incorrecta |
| T17 | Equipar sin consumo | A | test_equip_does_not_consume; test_unequip_replay_preserves_re_equipped_item |
| T18 | Consumo concurrente | A | test_concurrent_consume_replay |
| T19 | Compras saldo insuficiente | A | test_concurrent_insufficient_balance |
| T20 | Rollback compra/entrega | A | test_failed_delivery_rolls_back_bank_and_shop |
| T21 | Aislamiento usuarios | A | test_two_users_and_foreign_identifiers_only_show_own_records; permisos manuales |
| T22 | CSRF y origen WS | A | test_unowned_equipment_without_csrf_returns_403_without_writes; test_foreign_websocket_origin |
| T23 | Recorrido sin devtools | A | bootstrap oficial y recorrido manual |
| T24 | Migración copia antigua | P | Ensayos A/B; complejos bloqueados; excepción aprobada |
| T25 | Persistencia tras reinicio | A | Reinicio manual PostgreSQL y servidor |
| T26 | Rutas juegos existentes | A | Regresión y recorrido manual; no certificación integral de juegos |
| T27 | Cruces de rango | A | test_multiple_crossings_and_replay |
| T28 | Cambio concurrente y ABA | A | test_versioned_switch_replay_and_aba; test_stale_concurrent_switch |
| T29 | Concurrencia XP/stats/outfit | A | test_xp_and_stats; test_t29_historical_xp_and_manual_outfit en PostgreSQL |
| T30 | Configuración insegura | A | test_t30_required_and_invalid_settings; escenarios contemplados |

## 6. Regresión final y evidencias

GitHub Actions H1 validation, ejecución #10, push a main tras PR #3, duración total 10m 6s, Success. Confirmado mediante captura y salida Git del responsable. ZIP revisados directamente para este informe, CRC correcto y SHA256 coincidente con la salida local.

| Motor | Detectadas | Superadas | Omitidas | Fallos/errores | Tiempo suite |
|---|---:|---:|---:|---:|---:|
| SQLite | 1627 | 1614 | 13 | 0 | 552.612 s |
| PostgreSQL | 1627 | 1545 | 82 | 0 | 546.490 s |
| Total ejecuciones | 3254 | 3159 | 95 | 0 | — |

Las cifras son ejecuciones por motor, no 3254 pruebas distintas. Las omisiones corresponden a condiciones de motor/plataforma según revisión previa; T29 nueva se omite en SQLite y pasa en PostgreSQL. Las seis nuevas pruebas pasan en PostgreSQL; las cinco aplicables pasan en SQLite. Bootstrap: TECHNICALLY_READY, 12 outfits, 24 variantes, 12 fondos y sin cambios pendientes en modelos. Readiness no equivale a aprobación de producción.

| Artefacto local (no versionar) | SHA256 |
|---|---|
| `evidence/h1_final_acceptance_main/h1-sqlite.zip` | `BCF377A016CA0DB29300854AAFFB77067D6FF3827811577DC0832B18E7198D9E` |
| `evidence/h1_final_acceptance_main/h1-postgres.zip` | `038E5142821A5B71699F5FABBD7125D07D638422D5328E314E0E179056CFE488` |

Evidencias anteriores conservadas localmente: `evidence/h1_acceptance/reconciliation`, `evidence/h1_backup`, `evidence/h1_migration`, `evidence/h1_v451_backup`, `evidence/h1_v451_ci_main`. La reconciliación anterior de seis ejecuciones de V4.5 registró 9690 resultados, 9406 superados y 284 omisiones, sin fallos; no se suma a la regresión final como si fueran pruebas distintas.

## 7. Persistencia, incidencias y migración

- Backup PostgreSQL previo restaurado en base independiente; 78 tablas públicas y comprobaciones de datos coherentes. Backup previo a 0016: 312557 bytes, SHA256 `DFD1E7C3E9906DBDD470D83D818F2B9C82DD6126D37D6B687AEAF59C6B144541`; índice de restauración verificado, no se afirma restauración efectiva de este segundo dump.
- Migración 0016 aplicada a la base oficial: recuentos y agregados antes/después iguales. Cuatro eventos antiguos conservan snapshot NULL. Nueva concesión y replay verificaron respuesta histórica completa dentro de una transacción revertida; no se añadió XP permanente.
- INC-H1-001: referencias ATTACK/DEFENSE aclaradas como catálogo, no ranuras adicionales. INC-H1-002: snapshot XP nuevo resuelto. INC-H1-005: CI corregida. INC-H1-006: datos estadísticos incompatibles bloqueados sin modificación.
- T24 / INC-H1-004: ensayo A sobre base compatible sin transformación material; ensayo B sintético con transformación de catálogo y XP/evoluciones preservados. Casos económicos y de especialización complejos rechazados de forma segura. No existe acreditación de migración integral de una base real compleja. OBS-H1-007/008 (elegibilidad/rango legacy) quedan en reconciliación específica, no extrapolar al catálogo oficial.

## 8. Limitaciones y condiciones de continuidad

| Pendiente | Tratamiento |
|---|---|
| T24 legacy complejo | No migrar sin reconciliación individual, copia, ensayo y aprobación específica |
| XP anterior a 0016 | No reconstruir snapshots desconocidos ni inventar resultados históricos |
| Node.js 20 en acciones CI | Actualizar acciones y revalidar antes de producción |
| HSTS W005/W021 | Evaluar dominios, subdominios y política preload antes de publicar; no activar indiscriminadamente |
| INC-H1-003 favicon Quiz | Resolver en H3 |
| Bank e identidad locales | Autoridad transitoria hasta corte verificado H2 |
| Seguridad, carga y despliegue | Validación final P11–P12; no autorización pública actual |

## 9. Transición autorizada a H2

P5: servicio Bank independiente, persistencia propia, global_subject estable sin FK al User local, ledger auditable, operaciones idempotentes, OpenAPI, cliente Python, autenticación de servicio, pruebas de contrato y runbook. Consultar operaciones inciertas por clave; no interpretar timeout como fallo definitivo. Conciliar saldos y congelar escrituras durante un futuro corte; no sumar por email ni importar demo.

P6: identidad común con proveedor a coordinar, propuesta OIDC Authorization Code + PKCE, proyección local y mapping verificado. Sin proveedor real no se certifica SSO ni alta compartida.

P7: PurchaseIntent persistente, outbox de recompensas, recuperación y compensación controlada; no mantener locks durante HTTP ni prometer atomicidad distribuida. Conservar catálogo y reglas versionadas. No sustituir autoridad local hasta validar el corte y reconciliar datos.

El inicio autorizado es desarrollo P5, no activación automática de la economía remota. H3 y H4 permanecen pendientes. Los contratos externos y las decisiones de proveedor requieren coordinación y aceptación antes del corte.

## 10. Acta de aceptación

El responsable del proyecto manifestó expresamente el 20/12/2026:

> Apruebo H1 V4.5.1 de manera condicionada, acepto expresamente la limitación T24 y autorizo el inicio de H2. Prepara el documento oficial de cierre y los pasos para incorporarlo al repositorio.

Se registra esta decisión como aprobación de H1 dentro del alcance indicado, excepción explícita al requisito T24 y autorización de desarrollo H2. No es una firma digital certificada ni una aprobación de terceros. La publicación y los cortes de datos quedan excluidos. El cierre documental no altera la referencia funcional ni la lógica de negocio.

## 11. Fuentes y método

- DuckyArena Production Roadmap V2, especialmente P4-CALIDAD/01-PRUEBAS.md y encargos P5, P6 y P7.
- Código V4.5.1 y revisión de aceptación, matriz histórica `docs/production/H1/04_MATRIZ_ACEPTACION_T01_T30.md`, evidencias manuales y resultados compartidos durante H1.
- Artefactos finales `h1-sqlite (5).zip` y `h1-postgres (5).zip`, reabiertos para verificar cifras, hashes, nuevas pruebas y advertencias HSTS.
- Captura de ejecución #10 y salida PowerShell con commit local/remoto, archivo de pruebas versionado y comprobaciones finales.

El informe consolida la evaluación acumulada; no se ha repetido independientemente la suite completa para redactarlo. Ante discrepancias prevalecen los logs originales y la referencia técnica identificada. Este documento actualiza el estado de aceptación de los documentos históricos de H1, que se conservan como antecedentes.
