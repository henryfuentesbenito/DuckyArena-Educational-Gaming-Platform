# DuckyArena — Informe final y acta de cierre H2 P6

**Versión:** P6 V2 (incluye corrección V2.1) · **Fecha de aceptación:** 20/12/2026  
**Estado:** aprobado de manera condicionada; incorporación a main autorizada, pendiente de ejecución.  
**Referencia técnica validada:** `a40baa512df7941b486a2d81090691bfdacca92c`  
**Rama:** `feature/h2-p6-shared-identity`  
**Base:** `h2-p5-v2-approved`, `ef45d969184bc9d8fa3d4fbec2cf49d2d2f80a85`.

## 1. Objeto y alcance

Se acepta la implementación local de identidad compartida como base técnica para P7, conforme al Production Roadmap V2 y al alcance documentado en `docs/production/H2/P6.md`. No se certifica interoperabilidad con el proveedor real ni se autoriza producción. H1 y P5 conservan sus condiciones de aceptación. Bank interno sigue siendo la única autoridad económica operativa; no se activa doble escritura ni se transfieren saldos.

## 2. Entrega consolidada

| Componente | Resultado |
|---|---|
| Identidad | ExternalIdentity, relación OneToOne con Django User; unicidad de issuer y subject; conservación de PK local |
| Contrato global | SHA-256 hexadecimal de UTF-8(issuer + NUL + subject), propuesta pendiente de confirmación externa |
| Autenticación | OIDC Authorization Code, PKCE S256, state de un uso, nonce, validación RS256, emisor, audiencia y caducidad |
| Alta y acceso | Alta explícita, login conocido, rechazo de login desconocido; no vinculación por email ni copia de contraseñas |
| Seguridad | Rechazo de cuentas inactivas, staff, superuser, grupos y permisos individuales; protección de campos de identidad |
| Sesiones | Sesión local de una hora; logout local, sin revocación central ni refresh |
| Migración | Mapeo explícito verificado, simulación y aplicación por hash, confirmación de destino; preservación de relaciones por PK |
| Bank | Aprovisionamiento opcional y recuperación de pendientes; no migración de fondos por aprovisionar |
| Configuración | P6_ENABLED, P6_SIGNUP y P6_BANK apagados por defecto; HTTPS y controles de sesión para ensayo |
| Documentación | Contrato propuesto, configuración, migración, recuperación y restricciones en P6.md |

## 3. Historial técnico

- V1: `a05437844a701770061224950addff696b4deec5`; H1 Validation #21 y H2 Bank #7 superados.
- V2: nueve archivos afectados, 165 inserciones y 10 eliminaciones, incluyendo `identity.0002_immutable_identity` y cinco pruebas nuevas.
- V2.1: corrección puntual de aislamiento transaccional en `test_immutable`, sin desactivar protecciones. Consolidada con V2 en el commit de referencia.
- Validación local final: 20 pruebas Identity, 19 superadas, una omitida por requerir PostgreSQL, cero fallos/errores; 3.228 s. Repositorio limpio y rama remota coincidente según salida Git aportada.

## 4. Evidencias de aceptación

| Batería | Total | Superadas | Omitidas | Fallos/errores |
|---|---:|---:|---:|---:|
| H1 SQLite | 1647 | 1633 | 14 | 0 |
| H1 PostgreSQL | 1647 | 1565 | 82 | 0 |
| Total regresión | 3294 | 3198 | 96 | 0 |

Son ejecuciones contabilizadas, no casos funcionales únicos. Las omisiones no son éxitos. Identity aporta 20 pruebas por motor, incluidas en estos totales: 19 superadas y una omitida en SQLite, 20 superadas en PostgreSQL. No sumar de nuevo la batería local.

H1 Validation #22: éxito en 16 min 46 s, dos trabajos y dos artefactos, según captura del commit `a40baa5`. Los registros muestran 770.078 s (SQLite) y 930.139 s (PostgreSQL), `TECHNICALLY_READY`, `DUCKIES_CATALOG_OK: 12 outfits, 24 variants, 12 backgrounds`, migración identity.0002 aplicada, check sin incidencias y ausencia de cambios pendientes de migraciones.

H2 Bank #8: éxito en 43 s, trabajo bank en 36 s, según captura del mismo commit. No se dispone del registro detallado de esta ejecución; no se atribuye un número individual de pruebas ni se suma al total anterior.

### Integridad y trazabilidad

Verificación CRC de ambos ZIP sin errores. SHA-256 de los archivos recibidos:

| Archivo | SHA-256 |
|---|---|
| `h1-sqlite (11).zip` | `a06bfbaabf920961f5f6df4fc8df54274d1f1f3cb4815ce51396889b2deb449f` |
| `h1-postgres (11).zip` | `fd7aec77330594d89606571e2ec2868be6c856362839beb7ee0c825b140aac98` |

## 5. Resolución de incidencias

| Incidencia | Corrección y evidencia | Estado |
|---|---|---|
| INC-P6-001 | Elegibilidad centralizada; `test_permissions_and_groups` | Validada en escenarios probados; roles externos pendientes |
| INC-P6-002 | Protección ORM y triggers; `test_immutable` | Validada en alcance probado; límites SQL/DDL documentados |
| INC-P6-003 | Confirmación de NAME y nombre con p6_copy; `test_database_guard`, `test_mapping` | Validada en ensayo; aislamiento real no demostrado |
| INC-P6-004 | Recuperación de aprovisionamiento; `test_pending`, `test_unexpected_bank_failure` | Validada en escenarios simulados |
| INC-P6-005 | HTTPS, puerto 443, origen Bank y cookies; `test_bad_config`, `test_bad_bank_origin` | Validada en alcance probado |
| INC-P6-006 | Categorías fijas de registro sin datos sensibles de excepciones; pruebas de rechazo y recuperación | Incorporada; privacidad de proxy pendiente |
| INC-P6-007 | Savepoint en eliminación protegida; `test_immutable` | Resuelta en ambos motores |

Las cinco pruebas nuevas pasan en ambos motores. `test_parallel` pasa en PostgreSQL y se omite en SQLite. Las pruebas OIDC usan firma RSA real y transporte simulado; no constituyen una certificación externa. La regresión no demuestra cobertura exhaustiva de seguridad ni de migración real.

## 6. Limitaciones y condiciones pendientes

| ID | Limitación | Condición de resolución |
|---|---|---|
| LIM-P6-001 | Proveedor real NoTodoEsCodigo | Acordar emisor, cliente, endpoints, callback, alta y recuperación con responsable externo |
| LIM-P6-002 | Identificador global compartido | Confirmar estabilidad y no reciclaje de subject entre clientes; detener integración si difiere |
| LIM-P6-003 | Migración integral de usuarios reales | Mapeo verificado, copia aislada, backup/restauración, conciliación de titulares, XP, inventario y saldo; revisar roles y duplicados |
| LIM-P6-004 | OIDC independiente extremo a extremo | Ensayar alta, login desde ambas plataformas, rotación, recuperación, logout, sesiones y TLS |
| LIM-P6-005 | Activación económica efectiva | P7: intents, outbox, recuperación y conciliación; corte real sujeto a autorización posterior |
| LIM-P6-006 | Eliminación SQL directa en SQLite | ORM protege DELETE; PostgreSQL añade trigger de DELETE ordinario. DDL, TRUNCATE y propietarios requieren controles operativos |
| LIM-H1-T24 | Migración legacy compleja | Mantener excepción H1 y ensayos específicos antes de migrar datos incompatibles |
| LIM-OPS-001 | Node.js 20 obsoleto en CI | Actualizar acciones y repetir CI antes de publicación |
| LIM-OPS-002 | HSTS W005/W021 | Evaluar dominios, subdominios y preload antes de producción |
| LIM-OPS-003 | Seguridad pública y privacidad | HTTPS, secretos, permisos mínimos, cuotas, logs de proxy sin query de callback, revisión de roles y recuperación |

La confirmación de nombre de BD no acredita aislamiento. El mapeo inutiliza contraseñas locales e invalida sesiones anteriores; desactivar P6 no revoca por sí solo sesiones existentes ni restaura contraseñas. Mantener el alta externa cerrada hasta resolver cuentas preexistentes. No reasignar identidades manualmente. No autorizar fallback automático, doble escritura, compensaciones de entrega incierta ni migración real mediante esta acta.

## 7. Decisión formal del responsable

Declaración expresa recibida el 20/12/2026:

> Apruebo H2 P6 V2 de manera condicionada, acepto expresamente las limitaciones documentadas y autorizo su incorporación a main y el posterior inicio de H2 P7. Prepara el documento oficial de aceptación y cierre.

**Resolución:** P6 V2 aprobado de manera condicionada. No se requiere V3 para continuar dentro del alcance aceptado. Las limitaciones permanecen abiertas y no se convierten en pruebas superadas. No se autoriza despliegue público, alta externa real ni cambio de autoridad económica.

## 8. Cierre en Git y transición a P7

1. Incorporar esta acta en `docs/production/H2/DuckyArena_H2_P6_Informe_Final_y_Acta_de_Cierre.md` en la rama P6.
2. Commit documental y push; verificar CI del nuevo HEAD.
3. Abrir Pull Request hacia main, revisar cambios y checks, realizar merge autorizado.
4. Actualizar main local, comprobar CI de main y registrar hash de merge. Crear etiqueta anotada `h2-p6-v2-approved` únicamente sobre el commit de cierre validado y publicarla.
5. Iniciar P7 desde esa referencia oficial. Mantener Bank interno como autoridad mientras se desarrolla y ensaya la integración distribuida.

P7 debe implementar intents persistentes de compra, débito idempotente, entrega recuperable, compensación únicamente tras no entrega confirmada y bloqueo de entregas tardías; RewardEvent con destino XP capturado, outbox transaccional y entrega Bank recuperable con la misma clave. Debe conservar los contratos H1/P5/P6 y preparar congelación, conciliación y corte sin doble escritura. La autorización de inicio de desarrollo no equivale a autorización de corte real.

**Estado al emitir el acta:** aprobación formal recibida; commit documental, PR, merge, CI de main y etiqueta pendientes. No se atribuyen hashes futuros ni se declara realizado el cierre Git.
