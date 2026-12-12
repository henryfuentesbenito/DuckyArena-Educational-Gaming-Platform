# Omisiones
CSV adjunto: una fila por omisión y estado del mismo test en el otro motor. Los casos SQLite de corrupción física y auditoría IMMEDIATE se ejecutan en SQLite; no prueban equivalencia PostgreSQL. Las carreras PostgreSQL se ejecutan allí. Dos symlinks Windows por motor requieren Linux. Las dos pruebas de tipos PostgreSQL no sustituyen toda la cobertura de corrupción. Revisar cada fila antes de firmar.
- sqlite: {'ok': 1602, 'skipped': 13}
- postgres: {'ok': 1532, 'skipped': 83}
