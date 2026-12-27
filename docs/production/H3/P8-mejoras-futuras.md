# QuizArenas - Propuestas de evolucion futura

Fecha: 2026-12-27
Referencia: P8 V2.4.1

## 1. Finalidad

Conservar las propuestas de evolucion de QuizArenas
identificadas durante el desarrollo y la aceptacion.

Estas propuestas no son requisitos pendientes de P8.
No implican compromiso de implementacion inmediata.

Las prioridades son orientativas y deberan revisarse
antes de iniciar una nueva fase.

## 2. Quizzes personalizados para profesores

Prioridad propuesta: alta.
Complejidad estimada: alta.

- Creacion de quizzes propios.
- Editor de preguntas y respuestas.
- Explicaciones educativas.
- Fragmentos de codigo.
- Configuracion de tiempo y dificultad.
- Borradores y publicacion.
- Gestion de participantes.
- Control de la partida por el profesor.
- Estadisticas individuales y grupales.
- Exportacion de resultados.
- Reutilizacion de quizzes.

Antes de implementar, auditar las funcionalidades
existentes del modulo de quizzes clasicos.

Priorizar la reutilizacion del motor de QuizArenas
frente a mantener dos motores competitivos separados.

## 3. Modalidades de juego

Prioridad propuesta: alta.

### Modalidad competitiva oficial

- Preguntas procedentes del banco autorizado.
- Equipamiento tactico.
- Puntuacion competitiva.
- Recompensas XP y DC.

### Modalidad educativa personalizada

- Preguntas creadas por el profesor.
- Control del ritmo de la clase.
- Objetos tacticos opcionales.
- Estadisticas orientadas al aprendizaje.

Evaluar la desactivacion de recompensas economicas
reales en partidas personalizadas no verificadas.

Evitar que quizzes con respuestas conocidas permitan
obtener XP y DC de forma artificial.

## 4. Rediseno funcional del Inflador

Prioridad propuesta: alta.

Problema observado:

Si el distractor adicional aparece despues de que
el jugador haya visto las opciones originales,
puede identificarlo como una respuesta incorrecta.

Alternativas a estudiar:

- Aplicacion antes de revelar las respuestas.
- Fase tactica previa a la pregunta.
- Gestion de distractores de reserva.
- Reordenacion de opciones con criterios consistentes.

La solucion debera preservar la respuesta correcta,
la equidad competitiva y la autoridad del servidor.

## 5. Fase de preparacion tactica

Prioridad propuesta: alta.

Evaluar una fase breve previa a cada pregunta para
permitir la seleccion de ataques y defensas.

Propuesta inicial no vinculante:

1. Preparacion tactica de aproximadamente 5 segundos.
2. Resolucion de ataques y defensas.
3. Presentacion de la pregunta.
4. Tiempo de respuesta.
5. Resultados y explicacion.
6. Siguiente ronda.

Estudiar finalizacion anticipada cuando todos los
jugadores hayan confirmado sus decisiones.

Evitar tiempos muertos innecesarios cuando no existan
objetos disponibles.

Requiere revisar simultaneidad, prioridades, bloqueos,
reconexion, temporizadores y duracion de las partidas.

## 6. Equilibrio competitivo de objetos

Prioridad propuesta: media-alta.

- Evaluar utilidad real de cada objeto.
- Comparar niveles N1, N2 y N3.
- Analizar combinaciones de ataque y defensa.
- Evitar ventajas excesivas por acumulacion de objetos.
- Revisar seleccion de objetivos.
- Mejorar comprension de efectos y contraataques.
- Obtener datos de partidas reales antes de modificar
  las reglas de equilibrio.

## 7. Calidad y variedad de preguntas

Prioridad propuesta: alta.

- Evitar preguntas excesivamente similares.
- Mejorar diversidad dentro de cada tecnologia.
- Revisar distractores poco plausibles.
- Evitar patrones que permitan adivinar respuestas.
- Incorporar explicaciones educativas de calidad.
- Mejorar clasificacion por dificultad.
- Evaluar preguntas con codigo mas elaborado.
- Controlar repeticion entre partidas.

Coordinar estas mejoras con el banco de preguntas
y su futura API externa.

## 8. Experiencia audiovisual avanzada

Prioridad propuesta: media.

- Animaciones de combate mas elaboradas.
- Proyectiles y trayectorias diferenciadas.
- Impactos y particulas por objeto.
- Reacciones de los personajes.
- Animaciones de victoria personalizadas.
- Escenarios relacionados con las especializaciones.
- Mayor variedad de efectos sonoros.
- Sonido ambiental opcional.
- Musica original o con licencia compatible.
- Transiciones cinematograficas breves.

Conservar controles de sonido, accesibilidad,
movimiento reducido y rendimiento.

## 9. Estadisticas y aprendizaje

Prioridad propuesta: media-alta.

- Tiempo medio de respuesta.
- Rendimiento por tecnologia.
- Evolucion historica del jugador.
- Analisis de errores frecuentes.
- Revision completa de preguntas.
- Explicaciones posteriores a la partida.
- Estadisticas de objetos utilizados.
- Informes educativos para profesores.

## 10. Evolucion competitiva

Prioridad propuesta: media.

- Clasificaciones por tecnologia.
- Temporadas competitivas.
- Torneos.
- Partidas por equipos.
- Emparejamiento por nivel.
- Salas publicas y privadas.
- Desafios entre jugadores.
- Recompensas competitivas equilibradas.

Estas funcionalidades requieren una evaluacion
especifica de economia, seguridad y alcance.

## 11. Rendimiento y operacion

Prioridad propuesta: alta antes de produccion.

- Pruebas de carga en infraestructura representativa.
- Medicion de latencia p50, p95 y p99.
- Monitorizacion de errores y desconexiones.
- Observabilidad del motor distribuido.
- Pruebas de recuperacion de servicios.
- Validacion de integraciones externas.
- Analisis del consumo de recursos.
- Pruebas con jugadores reales autorizados.

Mantener la consistencia economica y la idempotencia.

## 12. Criterio para futuras iteraciones

No ampliar el alcance sin una necesidad definida.

Cada nueva fase debera establecer:

- Objetivo y alcance.
- Requisitos funcionales.
- Criterios de aceptacion.
- Impacto en economia y seguridad.
- Pruebas especificas.
- Validacion de rendimiento.
- Compatibilidad con DuckyArena.
- Plan de integracion y entrega.

P8 V2.4.1 constituye la base aceptada localmente
sobre la que podran desarrollarse estas mejoras.
