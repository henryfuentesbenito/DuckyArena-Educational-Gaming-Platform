# V4.1 — avance parcial P0/P1

Baseline recibido SHA256: `e306bb79fd6170f312b8e7a40e5c067d4b9be6bc507cfe9871afecbf31223dca`. Evidencia Windows V3.2: 1564 pruebas, 1562 superadas, 2 omitidas por WinError 1314, cero fallos/errores. Registro adjunto. No equivale a resultados V4.1.

## Cambios
- E06: eventos persistentes de rango por umbral cruzado en concesiones oficiales de XP de rama, dentro de la misma transacción; replay no duplica. Migración 0010 y prueba de cuatro ascensos.
- E04: bloqueo de perfil en cambio de especialización.

## Pendientes
E06: reconciliar XP preexistente sin inventar eventos históricos, exponer rango confirmado y usar evaluador de rangos. E04: versión ABA, clave persistente y captura de rama al inicio. E05: escritor único y migración. E07: RewardEvent y adaptadores. get_progress y errores tipados pendientes. E01–E03 requieren aceptación completa; P0 reproducibilidad independiente pendiente. P2–P4 no cerrados. No se ejecutó Django aquí por dependencia ausente.
