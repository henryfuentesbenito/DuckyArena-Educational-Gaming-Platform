# Contratos Ecomotor
| Operación | Entrada | Salida/garantía |
|---|---|---|
| ensure_ecomotor_initialized | user persistido | perfil coherente, replay sin reset |
| grant_historical_xp | profile, amount entero positivo, operation_key | evento, XP antes/después, etapas cruzadas |
| select_initial_specialization | profile, code | selección inicial o replay |
| switch_active_specialization | profile, target_code, expected_active_code, versión/clave nueva | FIRST_ACTIVATION/REACTIVATION/UNCHANGED |
| grant_specialization_xp | profile, amount, operation_key, specialization_code | evento y XP destino |
| redistribute_points | profile, mapa seis campos | stats y saldo libre |
| get_progress (nuevo) | user | snapshot etapa, nivel, XP, ramas, rango, elegibilidad, versión |
Las firmas nuevas son objetivo, no API existente. Integrations conserva wrappers existentes y añade argumentos de forma compatible. Errores tipados INVALID_INPUT, NOT_INITIALIZED, NOT_ELIGIBLE, CONFLICT, INCONSISTENT_STATE, TEMPORARY_FAILURE. No reparar silenciosamente datos corruptos. Lock perfil → stats/plan → progreso/eventos → Ducky; documentar orden común con Henry. Pruebas: alta concurrente, salto 0→1800, frontera 1999/2000, replay y conflicto, cambio A→B→A, XP tardía a A, redistribución sin saldo, rango múltiple, rollback al fallar Duckies.
