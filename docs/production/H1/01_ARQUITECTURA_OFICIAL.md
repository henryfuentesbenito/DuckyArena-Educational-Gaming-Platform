# Arquitectura H1
Django: users identidad local; Ecomotor XP, stats y RewardEvent; Duckies avatar e inventario; Bank Wallet/Transaction única autoridad DC; Shop compra atómica local; integrations coordina. SQLite desarrollo, PostgreSQL candidato producción; Redis para Channels en settings_production. Quiz/Training/Escape conservan integración existente; no se certifica contenido final. H2 separa Bank e identidad; no se comparte BD. No usar settings_team5_local en aceptación.
# P3 — Equipo 5: arranque principal
B01 crear comando nuevo bootstrap_production_catalog --check / --apply (nombres objetivo). Cargar catálogo versionado, validar duplicados, orden, umbrales, asociaciones, assets, precios y configuración; dry run no escribe; apply atómico local, repetir sin cambios. Si hay discrepancia, abortar con informe, nunca update_or_create indiscriminado. Registrar versión/hash instalada. Activar configuración oficial en proceso normal; readiness compara hash y DB. No usar AppConfig.ready para escribir BD ni señales demo. Bank interno real se aprovisiona mediante servicio explícito e idempotente durante H1, Shop mediante seed oficial explícito. No generar XP/DC gratis en rutas públicas.
B02 comandos objetivo desde clon limpio (Windows PowerShell):
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py bootstrap_production_catalog --apply
python manage.py check_ecomotor_readiness
python manage.py check
python manage.py runserver
```
El comando bootstrap aún no existe; es entregable. No usar --settings=config.settings_team5_local. Config principal puede usar SQLite en desarrollo; config.settings_production propuesta usa PostgreSQL y secretos obligatorios. `runserver` no es servidor de producción.
B03 migración: backup, inventario de datos demo/real, mapeo explícito team5-local-stage-1..7 y ramas a códigos oficiales, preservar IDs o remapear todas FK y códigos textuales, eventos, stats y outfits; no importar balances sintéticos. Ensayar en copia, comparar conteos, sumas XP y saldos, verificar rollback/restauración. Si BD nueva, no importar demo. No borrar archivos demo, aislarlos y probar que no se cargan en principal.
B04 recorrido: registro → login → onboarding → Arena → perfil/stats/museo/armario/inventario/Shop/Wallet; hecho de prueba autorizado en test concede XP, evolución y especialización; reiniciar servidor y verificar persistencia. Training/Escape sin contenido publicado muestran estado explícito; no activar TRAINING_DEMO_CONTENT. No confundir prueba con contenido final. H1 exige núcleo normal y regresión de juegos existentes, no publicación.

