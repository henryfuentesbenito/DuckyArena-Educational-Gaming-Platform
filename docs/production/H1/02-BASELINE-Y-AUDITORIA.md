# P0 — baseline y auditoría
Fuente: DuckyArena-EscapeRoom-main.zip, especificación Equipo5 V1 19/10, ERD global 19/10 y Kit Quiz producción V1. Inspección estática de archivos concretos, no ejecución.
| Evidencia | Hallazgo | Acción |
|---|---|---|
| config/settings.py | SQLite IMMEDIATE, DEBUG=True, InMemoryChannelLayer, TRAINING_DEMO_CONTENT=False | separar configuración segura producción |
| config/settings_team5_local.py | sustituye DuckiesConfig, DB aislada, activa contenido Training | no importar desde principal |
| devtools/team5_local/apps.py | asigna INITIAL_CONFIGURATION, signal Wallet, post_migrate Shop | sustituir por servicios y bootstrap explícitos |
| devtools/team5_local/seed.py | códigos team5-local, 7 épocas, 21 niveles, 5 ramas sintéticas | catálogo oficial versionado |
| apps/ecomotor/initialization_config.py | INITIAL_CONFIGURATION=None; loader no activa | instalar configuración oficial explícita |
| apps/ecomotor/management/commands/check_ecomotor_readiness.py | diagnóstico no activa | conservar y ampliar readiness |
| apps/ecomotor/player_stat_plan.py | 45+5, 50 libres, máximo 12, vectores candidatos | oficializar política, auditar rutas antiguas |
| apps/integrations/services.py | coordinador alta/XP/selección/cambio atómico local | conservar frontera |
| apps/portal/image_registry.py | mapas códigos oficiales y demo | publicar assets y validar rutas |
P0: registrar SHA del ZIP y commit Git real; instalar requirements en entorno limpio; inventariar migraciones, settings, comandos, rutas, fixtures, señales, referencias demo y escrituras ORM cruzadas; ejecutar check, migrate y tests en BD desechable; registrar fallos preexistentes y no ocultarlos. Comparar catálogo target existente con reglas V2 antes de migrar; no fusionar automáticamente. Entregar baseline.md con comandos, versión Python/Django/BD, logs, recuento tests, matriz de propietarios y PRs. Aceptación: reproducción por segundo desarrollador, sin cambios de datos reales.
