# V3.2 — estabilización de regresión
Base: ZIP V3 y parche V3.1 aplicado por el usuario. Evidencia V3.1: 1563 pruebas, 14 fallos (13 Quiz, 1 Escape), 2 omitidas, 0 errores. No se ha ejecutado Django en el entorno de preparación de V3.2 (dependencia no instalada).

Cambios:
- official_catalog.py: detección defensiva de configuración, incorpora parche V3.1 validado por el usuario.
- config/urls.py: LoginView redirige usuarios ya autenticados; conserva contraseña y validación de next de Django.
- quiz_games/tests.py: sustituye diez pruebas del flujo passwordless por diez pruebas del contrato compartido; añade rechazo de propietario sin privilegios. Las cuatro pruebas positivas de creación usan is_staff real únicamente en su caso de prueba. No se modifican permisos de game_create. La política actual permite a staff crear partidas de otros propietarios; la definición definitiva de rol docente/propiedad queda pendiente de coordinación, no se concede staff a usuarios reales.
- Escape: verifica href del enlace de temáticas mediante reverse, no etiqueta visual.

Omisiones: el registro V3.1 no identifica las dos pruebas omitidas. Hay skipTest condicionales en Ecomotor (incluidos enlaces simbólicos/junctions en Windows); no se puede atribuir las dos omisiones sin salida detallada. Ejecutar con --verbosity 2 para obtener nombres y motivos. No se han añadido omisiones.

Validación pendiente: python manage.py test quiz_games apps.escape_arenas --noinput; después python manage.py test --noinput --verbosity 2. Se espera 1564 pruebas detectadas (una adicional), no se garantiza resultado. H1 sigue pendiente de requisitos funcionales, T01–T30, PostgreSQL, seguridad y aceptación. No hay migraciones nuevas. No usar como entrega de producción.
