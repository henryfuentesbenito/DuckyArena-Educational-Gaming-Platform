# V4.1.5 — avance parcial
Base: V4.1.4, 105 pruebas específicas OK y regresión general confirmada por el usuario.

- Training: POST exercises/<number>/start/ captura destino por ejercicio y ciclo, copia a intento. Repetir inicio conserva destino. Los intentos anteriores no se reinterpretan. Clientes antiguos sin inicio conservan destino de ciclo; no se ha retirado ese camino. La fuente React llama al inicio; el bundle incluido sigue siendo el anterior hasta recompilar.
- Migración training 0013 añade dos campos anulables sin rellenar datos históricos.
- Guardas de solapamiento legacy/central en adaptadores Quiz y Training: bloquean liquidación si hay evidencia incompatible; no reconstruyen ni modifican saldos. No es una reconciliación exhaustiva. Quiz comprueba también que la opción seleccionada es correcta.
- Estadísticas: la ruta oficial de allocate_stat_points ya delega en player_stat_plan; se conserva el historial y la ruta de configuraciones antiguas. No se ha completado migración ni retirada legacy.
- Cuatro pruebas nuevas (tres guardas, una atribución por ejercicio). No ejecutadas aquí: Django no instalado. Falta prueba HTTP de inicio, concurrencia, migración sobre copia real, reconciliación completa y PostgreSQL. Escape queda P10.

## Compilar Training en PowerShell
Desde la raíz: cd training_frontend; npm ci; $env:VITE_TEAM5_SESSION_MODE='true'; npm run build; cd ..
No publicar si falla la compilación o las pruebas. El ZIP conserva el bundle anterior para compatibilidad.

## Validación
python manage.py migrate
python manage.py bootstrap_production_catalog --apply
python manage.py bootstrap_production_catalog --check
python manage.py check_ecomotor_readiness
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test apps.ecomotor.test_reward_reconciliation_v415 apps.ecomotor.test_reward_adapters_v414 apps.ecomotor.test_reward_service apps.training quizzes quiz_games --noinput
python manage.py test --noinput
