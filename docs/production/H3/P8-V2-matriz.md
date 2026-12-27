# P8 V2 · Evidencia de los 70 casos

Fuentes del kit V1, documentos 16 y 28, con adenda V1.1. Base d39504c. Las rutas se expresan como etiquetas de Django. Los registros del ZIP son locales. El SHA del nuevo commit y las ejecuciones de GitHub se deben añadir al PR tras integrar. Un caso parcial conserva el criterio que falta en la última columna.

| ID | Criterio | Estado | Prueba | Pendiente o alcance |
|---|---|---|---|---|
| T01 | JSON válido → Importa copia estable | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_candidates` · `quiz_games.test_p8.ArenaTests.test_pin_collision_and_frozen_bank` | — |
| T02 | JSON duplicado o incorrecto → Rechazo atómico | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_schema` · `quiz_games.test_p8_v2.Additional.test_import_atomic` | — |
| T03 | Proveedor insuficiente/caído → Error sin sala parcial | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_missing_provider` · `quiz_games.test_p8.ArenaTests.test_unavailable_corrupt_bank` | — |
| T04 | Inicio no host → 403 sin cambios | Verificado en laboratorio | `quiz_games.test_p8_v2.Additional.test_http_permissions` | — |
| T05 | PIN colisión → Reintento seguro | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_pin_collision_and_frozen_bank` | — |
| T06 | Join repetido → Un participante | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_join_and_host` | — |
| T07 | Respuesta de otra ronda → Rechazo | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_round_authority` | — |
| T08 | Respuesta fuera de plazo HTTP y WS → Sin acierto ni premio | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_expired` · `quiz_games.test_p8_distributed.Distributed.test_two_servers` | — |
| T09 | Respuesta duplicada simultánea → Una fila y puntuación | Verificado en laboratorio | `quiz_games.test_p8.ArenaRace.test_parallel_answers` | — |
| T10 | Opción ajena/oculta → Rechazo | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_round_authority` | — |
| T11 | Inspección payload antes cierre → Sin soluciones | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_no_solution_or_hidden_and_permissions` · `quiz_games.test_p8_distributed.Distributed.test_two_servers` | — |
| T12 | Reconexión → Mismo reloj y estado | Verificado en laboratorio | `quiz_games.test_p8_distributed.Distributed.test_two_servers` | — |
| T13 | Avance anticipado → Rechazo | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_round_authority` | — |
| T14 | Cierre automático tras caída worker → Recuperación | Verificado en laboratorio | `quiz_games.test_p8_distributed.Distributed.test_two_servers` | — |
| T15 | Equipar sin usar → Sin consumo | Verificado en laboratorio | `quiz_games.test_p8_v2.Additional.test_equipment_slots` | — |
| T16 | Slot bloqueado → Rechazo | Verificado en laboratorio | `quiz_games.test_p8_v2.Additional.test_equipment_slots` | — |
| T17 | Humo niveles 1–3 → Duración correcta | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_variants` | — |
| T18 | Inflador niveles 1–3 → N extras falsos | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_variants` · `quiz_games.test_p8.ArenaTests.test_inflator_consumption_and_replay` | — |
| T19 | Inflador sin extras → Sin consumo | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_insufficient_extras` | — |
| T20 | Overclock niveles 1–3 → Reloj por tramos | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_variants` · `quiz_games.test_p8.ArenaTests.test_piecewise_clock` · `quiz_games.test_p8_v2.Recovery.test_clock_cap` | — |
| T21 | Firewall compatible/incompatible → Bloqueo según nivel | Verificado en laboratorio | `quiz_games.test_p8_v2.Additional.test_firewall_levels` | — |
| T22 | Filtro niveles 1–3 → Correcta y una falsa conservadas | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_filter_inflator` · `quiz_games.test_p8.ArenaTests.test_variants` | — |
| T23 | Slow-Time niveles 1–3 → Reloj por tramos | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_variants` · `quiz_games.test_p8_v2.Recovery.test_clock_cap` | — |
| T24 | Ataque repetido → Sin doble consumo | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_inflator_consumption_and_replay` | — |
| T25 | Payload cambiado mismo request → Conflicto | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_receipt_recovery` | — |
| T26 | Inventario agotado o desequipado → Sin efecto | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_rollback_and_unequip` · `quiz_games.test_p8_v2.Recovery.test_filter_inflator` | — |
| T27 | Dos consumos simultáneos → Sin negativo | Verificado en laboratorio | `quiz_games.test_p8_distributed.Races.test_consumption` | — |
| T28 | Fallo tras consumo antes commit → Rollback | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_rollback_and_unequip` | — |
| T29 | Fallo broadcast tras commit → Snapshot recupera efecto | Parcial | `quiz_games.test_p8_v2.Additional.test_broadcast_failure` | Recuperación tras respuesta. Falta fallo de difusión tras consumo. |
| T30 | Finalización doble → Un resultado | Verificado en laboratorio | `quiz_games.test_p8_v2.Additional.test_last_round_replay` | — |
| T31 | Liquidación doble worker → Un crédito y XP | Verificado en laboratorio | `quiz_games.test_p8_distributed.Races.test_settlement` | — |
| T32 | Fallo Bank → Rollback XP y retry | Parcial | `quiz_games.test_p8_v2.External.test_bank_timeout` · `quiz_games.test_p8.ArenaTests.test_settlement_failure_rolls_back_and_retries` | Timeout de Bank simulado. P7 conserva XP y reintenta DC. Sin Bank remoto real. |
| T33 | Cero aciertos → NO_REWARD | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_zero_and_get_read_only` | — |
| T34 | Cancelación → Sin premio | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_cancel_no_reward` | — |
| T35 | Rama cambiada → XP a rama capturada | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_destination_branch` | — |
| T36 | GET ranking repetido → Sin efectos | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_zero_and_get_read_only` | — |
| T37 | Avatar tras evolución → Oficial | Verificado en laboratorio | `quiz_games.test_p8_v2.Additional.test_evolved_avatar` | — |
| T38 | Migración legado → Historial intacto | Verificado en laboratorio | restore.py · restore.log | Historial sintético en PostgreSQL. |
| T39 | XSS en pregunta → Texto escapado | Pendiente | — | Verificar renderizado inerte en navegador. |
| T40 | WS usuario ajeno → Rechazo | Verificado en laboratorio | `quiz_games.test_p8.ArenaIntegration.test_socket` · `quiz_games.test_p8_distributed.Distributed.test_two_servers` | — |
| T41 | Carga multijugador → Métricas documentadas | Parcial | `quiz_games.test_p8.ArenaTests.test_full_room` · `quiz_games.test_p8.ArenaRace.test_parallel_answers` · `quiz_games.p8_load.Load.test_ten_rooms` | Diez salas medidas. Se supera el umbral de latencia. Ver carga.log. |
| T42 | Flujo Arena completo → Saldo XP inventario coherentes | Parcial | `quiz_games.test_p8.ArenaTests.test_finish_and_reward_replay` | Falta recorrido completo desde Arena en navegador. |
| T43 | guardia activa concurrente | Verificado en laboratorio | `quiz_games.test_p8_distributed.Races.test_guard` | — |
| T44 | 30 jugadores y rechazo 31 | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_full_room` | — |
| T45 | 5/30 preguntas y límites | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_limits_and_host` · `quiz_games.test_p8.ArenaTests.test_candidates` | — |
| T46 | 60 s absoluto | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_clock_cap` | — |
| T47 | rama histórica al inicio y especialización posterior | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_historical_destination` | — |
| T48 | rama A→B antes de liquidar | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_destination_branch` | — |
| T49 | filtro/inflador en ambos órdenes | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_filter_inflator` | — |
| T50 | firewall niveles y consumo doble actor/defensor | Verificado en laboratorio | `quiz_games.test_p8_v2.Additional.test_firewall_levels` | — |
| T51 | expiración de tasas durante caída worker | Parcial | `quiz_games.test_p8_v2.Recovery.test_clock_cap` | Reloj por tramos sin proceso. Falta caída y reinicio durante efectos. |
| T52 | eventos privados sin fuga | Verificado en laboratorio | `quiz_games.test_p8_distributed.Distributed.test_two_servers` | — |
| T53 | dos procesos ASGI | Verificado en laboratorio | `quiz_games.test_p8_distributed.Distributed.test_two_servers` | — |
| T54 | proveedor externo caído durante partida | Parcial | `quiz_games.test_p8.ArenaTests.test_pin_collision_and_frozen_bank` | Eliminación del lote local. API de Óscar pendiente. |
| T55 | rollback migración | Verificado en laboratorio | restore.py · restore.log | 0009 → 0007 → 0009 antes de generar partidas P8. Revertir elimina tablas P8. |
| T56 | restauración backup | Verificado en laboratorio | restore.py · restore.log | pg_dump y pg_restore entre dos bases de ensayo. Comparación de datos y replay. |
| T57 | 540 preguntas revisadas | Parcial | `quiz_games.test_p8.ArenaTests.test_candidates` | 540 candidatas válidas. Pendiente revisión pedagógica. |
| T58 | mismo request distinto payload | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_receipt_recovery` | — |
| T59 | abandono lobby libera guardia | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_leave_and_guard` | — |
| T60 | expiración entre rondas | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_closed_timeout` | — |
| T61 | host no participante | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_limits_and_host` | — |
| T62 | igualdad recompensas planes | Pendiente | — | Comparar todos los planes habilitados. |
| T63 | cero aciertos | Verificado en laboratorio | `quiz_games.test_p8.ArenaTests.test_zero_and_get_read_only` | — |
| T64 | ranking desempate | Verificado en laboratorio | `quiz_games.test_p8_v2.Additional.test_tie` | — |
| T65 | compatibilidad rutas legacy | Verificado en laboratorio | rutas.py · rutas.log | 22 rutas HTTP y control WS en ambas configuraciones. |
| T66 | reintento outbox | Verificado en laboratorio | `quiz_games.test_p8_v2.External.test_bank_timeout` · `quiz_games.test_p8.ArenaIntegration.test_external_queue` | — |
| T67 | cancelación conserva consumos | Verificado en laboratorio | `quiz_games.test_p8_v2.Recovery.test_filter_inflator` | — |
| T68 | prueba carga y métricas | Parcial | `quiz_games.p8_load.Load.test_ten_rooms` | No se acredita el objetivo de carga. Consultar carga.log. |
| T69 | acceso historial ajeno | Verificado en laboratorio | `quiz_games.test_p8_v2.Additional.test_http_permissions` | — |
| T70 | smoke producción | Pendiente | — | Despliegue bloqueado. Requiere autorización y entorno. |
