# Matriz T01–T30 — evidencia heredada V4.4.5
No equivale a aprobación formal. Cada fila debe ser revisada por responsable y repetida en V4.5.
| ID | Escenario | Esperado | Evidencia y estado |
|---|---|---|---|
| T01 | BD vacía migrate/bootstrap dos veces | mismo catálogo y hash | Evidencia automática favorable; aceptación pendiente — test_apply_twice_and_check |
| T02 | catálogo incompatible | rollback y diagnóstico | Evidencia automática favorable; aceptación pendiente — test_incompatible_slot_rolls_back |
| T03 | alta simultánea mismo usuario | un perfil/stats/Ducky/wallet | Evidencia automática favorable; aceptación pendiente — test_concurrent_onboarding |
| T04 | fallo de outfit en alta | rollback local | Evidencia parcial / revisar — test_statistics_creation_failure_rolls_back_profile (parcial: no fallo outfit) |
| T05 | XP 0→1800 | seis eventos evolución, outfit final | Evidencia automática favorable; aceptación pendiente — test_xp_replay |
| T06 | XP replay y payload distinto | sin duplicación; conflicto | Evidencia parcial / revisar — test_replayed_xp_does_not_duplicate_events (parcial: conflicto payload revisar) |
| T07 | 1999/2000 XP | no elegible/elegible | Evidencia automática favorable; aceptación pendiente — test_official_specialization_boundary |
| T08 | rama A→B→A | XP y reparto conservados | Evidencia parcial / revisar — test_switch_updates_outfit_and_preserves_per_spec_progress (parcial: reparto A→B→A revisar) |
| T09 | XP tardía a A | solo A cambia | Evidencia automática favorable; aceptación pendiente — test_late_xp_goes_to_explicit_branch |
| T10 | redistribución saldo cero | permitido dentro de presupuesto | Evidencia automática favorable; aceptación pendiente — test_official_redistribution_after_spending_all_points |
| T11 | cambio época | 45 nuevos +5 libres | Evidencia automática favorable; aceptación pendiente — test_xp_and_stats |
| T12 | 50 libres y máximo 12 | validación atómica | Evidencia parcial / revisar — Revisar límites 50/12 y rollback |
| T13 | outfit ajeno/futuro | rechazo | Evidencia automática favorable; aceptación pendiente — test_cannot_choose_other_specialization_outfit; test_future_historical_outfit_is_locked |
| T14 | replay XP tras outfit manual | no sobrescribe | Evidencia parcial / revisar — test_replay_preserves_manual_historical_outfit (parcial: replay XP específico) |
| T15 | 24 imágenes | recursos existentes | Evidencia parcial / revisar — audit_duckies_catalog (ejecutar V45) |
| T16 | equipar sin propiedad/slot | rechazo | Evidencia parcial / revisar — test_cannot_equip_other_users_item (parcial: slot) |
| T17 | equipar/desequipar | sin consumo | Evidencia automática favorable; aceptación pendiente — test_equip_does_not_consume; test_unequip_replay_preserves_re_equipped_item |
| T18 | consumo repetido y simultáneo | una unidad, nunca negativo | Evidencia automática favorable; aceptación pendiente — test_concurrent_consume_replay |
| T19 | dos compras saldo insuficiente | una válida como máximo | Evidencia automática favorable; aceptación pendiente — test_concurrent_insufficient_balance |
| T20 | fallo grant tras debit H1 | rollback local | Evidencia automática favorable; aceptación pendiente — test_failed_delivery_rolls_back_bank_and_shop |
| T21 | usuario A intenta operar B | 403/404 sin efectos | Evidencia automática favorable; aceptación pendiente — test_cannot_equip_other_users_item; test_two_users_and_foreign_identifiers_only_show_own_records |
| T22 | POST sin CSRF / WS origen inválido | rechazo | Evidencia automática favorable; aceptación pendiente — test_unowned_equipment_without_csrf_returns_403_without_writes; test_foreign_websocket_origin |
| T23 | principal sin devtools | recorrido completo núcleo | Evidencia parcial / revisar — Recorrido manual pendiente |
| T24 | migración copia antigua | conserva datos reales | Evidencia parcial / revisar — Copia antigua representativa pendiente |
| T25 | restart | estado persistido | Evidencia parcial / revisar — Reinicio manual pendiente |
| T26 | Quiz/Training/Escape rutas existentes | sin regresión respecto baseline | Evidencia parcial / revisar — Suite general verde; recorrido rutas pendiente |
| T27 | rank cruza varios umbrales | eventos únicos | Evidencia automática favorable; aceptación pendiente — test_multiple_crossings_and_replay |
| T28 | cambio rama concurrente stale | conflicto, sin ABA | Evidencia parcial / revisar — test_stale_concurrent_switch (parcial: ABA explícito revisar) |
| T29 | locks XP/stats/outfit simultáneos | consistencia o retry acotado | Evidencia parcial / revisar — test_xp_and_stats (parcial: retry y otras combinaciones) |
| T30 | configuración producción incompleta | no arranca de forma insegura | Evidencia parcial / revisar — test_production_missing_secret_fails (parcial: demás variables) |
