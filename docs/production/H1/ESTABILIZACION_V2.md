# Estabilización V2 — corrección focalizada

Base: ZIP aportado por el usuario DuckyArena_H1_avance_parcial(1).zip.

- Fixture de integración Duckies recupera el Wallet inicializado, sin duplicarlo.
- Fixtures de equipamiento de defensa y ataque usan ordinales y ranuras desbloqueadas.
- Registro visual Siglo XX corregido para sistemas sensibles a mayúsculas.
- Sin cambios de lógica Bank, Shop, Training ni reglas de equipamiento.

Validación: análisis sintáctico Python; Django no instalado en el entorno de preparación. Ejecutar pruebas Duckies y regresión en entorno del usuario. No se certifica H1 ni se resuelven todavía los problemas de migraciones, estadísticas, Quiz o Training HTTP 503.
