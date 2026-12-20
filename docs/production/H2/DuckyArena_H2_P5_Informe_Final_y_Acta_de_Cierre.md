# DuckyArena — Informe final y acta de cierre H2 P5

**Versión:** P5 V2 · **Fecha de aceptación:** 20/12/2026  
**Estado:** aprobado de manera condicionada; incorporación a main autorizada, pendiente de ejecución.  
**Referencia técnica validada:** `42140fd59786f05e49a5eab6017da2fec5c37b82`  
**Rama:** `feature/h2-p5-external-bank`

## 1. Objeto y alcance

Se acepta el servicio independiente DuckyBank como base técnica para H2 P6 y P7, conforme al alcance de P5 del Production Roadmap V2. La aceptación no supone la finalización de H2, la activación de la economía externa ni la autorización de producción. H1 conserva su aprobación condicionada y Bank local sigue siendo la única autoridad económica operativa de DuckyArena.

## 2. Entrega consolidada

| Componente | Resultado |
|---|---|
| Servicio independiente | Django, PostgreSQL separado y Docker Compose de ensayo |
| Contrato | API documentada en `docs/production/H2/duckybank.yaml` |
| Identidad económica | Wallet por identificador global; vinculación real pendiente P6 |
| Operaciones | Aprovisionamiento, saldo, historial, créditos, débitos, consulta por clave y reversión controlada |
| Consistencia | Transacciones, bloqueos, claves persistentes, rechazo de conflictos, protección del ledger y rechazos |
| Seguridad | Client credentials, tokens temporales, permisos por emisor y titular; aceptación de laboratorio |
| Cliente | Recuperación de respuestas inciertas, reintentos con misma clave y renovación ante 401 |
| Migración | Exportación desde copia PostgreSQL, mapeo explícito, importación de ensayo y conciliación |
| Integración H1 | Sin corte económico ni doble escritura; Shop y Rewards permanecen locales |

## 3. Historial técnico

- V1: `d39b1ab`, desarrollo integral del servicio y cliente. H2 Bank #1 superado.
- V2: `42140fd59786f05e49a5eab6017da2fec5c37b82`, estabilización de seguridad, recuperación y conciliación. Nueve archivos afectados, 195 inserciones y 49 eliminaciones según la aplicación local del parche.
- Base H1: etiqueta `h1-v4.5.1-approved`. Se conserva su acta y la excepción T24.

## 4. Evidencias de aceptación

| Batería | Total | Superadas | Omitidas | Fallos/errores |
|---|---:|---:|---:|---:|
| H1 SQLite | 1627 | 1614 | 13 | 0 |
| H1 PostgreSQL | 1627 | 1545 | 82 | 0 |
| P5 servicio PostgreSQL | 18 | 18 | 0 | 0 |
| P5 cliente Python | 4 | 4 | 0 | 0 |
| Total | 3276 | 3181 | 95 | 0 |

Son ejecuciones de pruebas, no necesariamente casos funcionales únicos. Las 95 omisiones corresponden a H1 y no se contabilizan como éxitos. H1 mantiene el mismo recuento que en su cierre. Los registros H1 muestran `TECHNICALLY_READY`, `DUCKIES_CATALOG_OK: 12 outfits, 24 variants, 12 backgrounds` y ausencia de cambios de migración. Los tiempos de regresión fueron 757.046 s (SQLite) y 809.556 s (PostgreSQL).

H2 Bank #2: [ejecución 50673986497](https://github.com/henryfuentesbenito/DuckyArena-Educational-Gaming-Platform/actions/runs/50673986497), éxito en 48 s según captura. H1 Validation #16: éxito en 14 min 37 s según captura del mismo commit abreviado.

El registro H2 confirma cuatro pruebas del cliente (0.003 s), 18 del servicio (1.159 s), `No changes detected`, `DRY_RUN_ROLLED_BACK`, `OK HTTP, lost response, replay, debit, reversal, history, net change 0 DC` y conciliación final `OK wallets=1 entries=4 DC=0`. El ensayo es sintético; no acredita migración de titulares reales.

### Integridad y trazabilidad de archivos recibidos

Se verificó la integridad CRC de los tres ZIP sin errores. SHA-256:

| Archivo | SHA-256 |
|---|---|
| `logs_136927514435.zip` | `31f7049ee8d2d7e6f1d479298d5b890ba5c421fc748baa04d500f12c4803e37d` |
| `h1-sqlite (8).zip` | `89bd91eafa5ba463967faa2e97dd1b69d02cb115327712628a0cb028f8df3521` |
| `h1-postgres (8).zip` | `ec8f0cef4baa69cad844ae209d17b35efa9a8eb70b4fe072e03446432f63728e` |

## 5. Resolución de incidencias V1

| Incidencia | Corrección y evidencia | Estado |
|---|---|---|
| INC-P5-001 | Validación de respuestas recuperadas; test_invalid, test_lost, test_malformed y smoke HTTP | Acreditada en escenarios probados |
| INC-P5-002 | Migración 0004_immutable_rejection y test_rejection_immutable | Incorporada; batería superada |
| INC-P5-003 | Historial global optativo, permisos read e history_global, titular autorizado; test_global_history | Incorporada; batería superada |
| INC-P5-004 | Renovación ante 401; test_renew y test_expired_and_revoked | Incorporada; batería superada |
| INC-P5-005 | --expected-database y prefijo h2_rehearsal_; ensayo de importación y rollback | Parcial; aislamiento real no demostrado |

Los nombres de las pruebas Bank se verificaron en los parches V1/V2; el log de CI no enumera individualmente las 18 pruebas. Se añadieron también test_cross_subject_key, test_overflow y test_reversal_race. El ensayo test_import acredita rollback, aplicación sintética y rechazo de reimportación; no acredita por sí solo todos los casos de hash incorrecto, incompatibilidad de datos o migración real. No se declara cobertura exhaustiva ni certificación OAuth2 externa.

## 6. Condiciones y riesgos pendientes

| ID | Limitación | Condición de resolución |
|---|---|---|
| L01 | T24 H1, migración legacy compleja | Mantener excepción anterior; no migrar datos incompatibles sin ensayo específico |
| L02 | Identidades reales y mapeo de titulares | P6/P7: identificador estable verificado; no inferir por correo |
| L03 | NoTodoEsCodigo y autenticación definitiva | Validación del proveedor y contrato real antes de integración efectiva |
| L04 | Corte económico y operaciones distribuidas | P7: intents, outbox, recuperación, compensación controlada, congelación y conciliación; autorización expresa |
| L05 | Seguridad pública | H4: HTTPS, proxy confiable, secretos, roles de BD separados, permisos mínimos, revisión de cuotas y autorización |
| L06 | HSTS W005/W021 | Evaluar configuración segura de dominios y preload antes de producción |
| L07 | Node.js 20 obsoleto en acciones CI | Actualizar acciones y repetir CI antes de publicación |
| L08 | Cobertura parcial de migración y seguridad | Pruebas específicas adicionales antes de corte real; nombre de BD no garantiza aislamiento |

No se autoriza fallback automático a Bank local después de un futuro corte, doble escritura, compensación de una entrega incierta ni migración de datos reales por esta acta. La decisión de historial global optativo conserva por defecto la separación por emisor. La aceptación del servicio en laboratorio no equivale a aceptación de seguridad de producción.

## 7. Decisión formal del responsable

Declaración expresa recibida el 20/12/2026:

> Apruebo H2 P5 V2 de manera condicionada, acepto expresamente las limitaciones documentadas y autorizo su incorporación a main y el posterior inicio de H2 P6. Prepara el documento oficial de aceptación y cierre.

**Resolución:** P5 V2 aprobado de manera condicionada. No se requiere V3 para continuar dentro del alcance aceptado. Las limitaciones permanecen abiertas y no se convierten en pruebas superadas. No se autoriza despliegue público ni cambio de autoridad económica.

## 8. Cierre en Git y transición a P6

1. Incorporar esta acta en `docs/production/H2/DuckyArena_H2_P5_Informe_Final_y_Acta_de_Cierre.md` en la rama P5.
2. Commit documental y push; verificar CI del nuevo HEAD.
3. Abrir Pull Request hacia main, revisar cambios y checks, realizar merge autorizado.
4. Actualizar main local, comprobar CI de main y registrar hash de merge. Crear etiqueta propuesta `h2-p5-v2-approved` únicamente sobre el commit de cierre validado y publicarla.
5. Iniciar P6 desde esa referencia, manteniendo Bank local operativo. P6 debe establecer identidad global estable y proyección local, sin copiar contraseñas ni asumir proveedor real disponible.

**Estado al emitir el acta:** aprobación formal recibida; commit documental, PR, merge, CI de main y etiqueta aún pendientes. No se atribuyen hashes futuros ni se declara realizado el cierre Git.
