# V4.1.2 — avance parcial
Base V4.1.1.1: 180 pruebas específicas OK, regresión global confirmada verbalmente por usuario, sin registro exacto.
E06: confirmed_rank persistido; evaluador existente usado en concesión oficial; migración 0013 reconcilia XP previa de códigos oficiales, eventos sin XP de origen llevan FK nula (no se inventa una concesión). Migración de datos deliberadamente irreversible: conservar copia previa.
E05: distribute_points delega escritura en redistribute_points; se conserva adaptador legado y queda pendiente migrar planes históricos y retirar rutas antiguas.
Consulta get_progress: snapshot local autorizado por llamador, sin inicialización implícita. Errores tipados y validación completa de coherencia pendientes.
E04: prueba de XP tardía explícita; captura persistente al inicio de cada juego y retirada de llamadas sin versión pendientes. E07 pendiente.
No se ejecutó Django en este entorno. Validar migraciones, regresión y PostgreSQL antes de aceptar P1.
