# Scrum + TBD Playbook: Guía Operativa del Equipo
**Proyecto:** miweb (Calculadora / API de Servicios Financieros)  
**Versión:** 3.0 (propuesta para validar en el Taller 6)<br>
**Facilitador / Autor:** Harold M  

---

## 1. Principios Acordados (Las 5 Reglas del Equipo)
1. **La rama `main` es sagrada y siempre releasable:** El código en `main` debe compilar, superar las pruebas automatizadas y estar listo para desplegar a producción en cualquier instante.
2. **Ramas efímeras (Short-lived branches):** Ninguna rama de feature puede vivir más de 24 horas sin integrarse a `main`. Si una tarea toma más tiempo, debe dividirse en sub-tareas más pequeñas.
3. **Lotes pequeños (Small Batches):** Favorecemos Pull Requests pequeños (menos de 200–300 líneas de código). Son más fáciles de revisar, no generan conflictos y reducen el riesgo.
4. **Desacoplar Despliegue de Lanzamiento:** Desplegar a producción es un proceso técnico continuo y automatizado; liberar la funcionalidad al usuario final es una decisión de negocio mediante **Feature Toggles (Feature Flags)**.
5. **Cultura "Stop the Line" (Paren las máquinas):** Si el pipeline de `main` se rompe, la prioridad absoluta de todo el equipo es devolver `main` a verde antes de mergear cualquier otro cambio.

---

## 2. Roles Adaptados a TBD + CD

### Product Owner (PO)
* **Responsabilidad:** Prioriza no solo por valor de negocio, sino considerando el riesgo de despliegue y el tamaño del lote.
* **Práctica clave:** Participa activamente en el rebanado vertical (*story slicing*) y administra el ciclo de vida de los Feature Flags (cuándo encender, apagar o retirar un toggle).
* **Compromiso:** *"Diseñaré historias que puedan desplegarse de forma incremental en producción mediante Feature Flags sin esperar al final del sprint."*

### Developers
* **Responsabilidad:** Ownership colectivo del pipeline de CI/CD y estabilidad de `main`.
* **Práctica clave:** Integración diaria a `main`, desarrollo guiado por pruebas (TDD o tests rigurosos en Pytest) y revisión prioritaria de PRs.
* **Compromiso:** *"Ninguna rama mía vivirá más de un día. Priorizaré revisar los PRs de mis compañeros sobre escribir código nuevo."*

### Scrum Master
* **Responsabilidad:** Facilitar la disciplina de integración continua y eliminar las fuentes de fricción y miedo al despliegue.
* **Práctica clave:** Monitorear métricas de flujo (Lead Time, Cycle Time, salud del CI) y asegurar que el equipo tenga tiempo para mejorar la infraestructura y pruebas.
* **Compromiso:** *"Protegeré al equipo para que arreglar un pipeline en rojo sea la tarea prioritaria y velaré por que no existan bloqueos en las revisiones de código."*

---

## 3. Reglas de Oro de Integración a Main
* **Branch Protection:** La rama `main` está protegida en GitHub. Requiere al menos 1 revisión aprobada y que todos los checks de CI (`ruff` y `pytest`) estén en verde.
* **Tiempo de revisión:** Un PR debe ser revisado en un máximo de 2 a 4 horas laborales tras ser solicitado.
* **Límite de tamaño:** Máximo 300 líneas de cambio por PR (excluyendo migraciones o archivos autogenerados).
* **Feature Flag obligatorio:** Todo código que represente trabajo en progreso (WIP) o funciones incompletas debe entrar a `main` protegido por un Feature Toggle apagado por defecto.
* **Regla de los 10 minutos:** Si un cambio en `main` genera fallas en producción o en el CI, el equipo tiene 10 minutos para corregirlo; si no, se ejecuta un `git revert` inmediato.

---

## 4. Definition of Ready (DoR) - Criterios para Entrar al Sprint
Una historia de usuario o incremento **NO puede ingresar al Sprint Backlog** si no cumple con:
- [ ] **Sliceada para $\le 1$ día:** El ítem está descompuesto para que un desarrollador pueda codificarlo, testearlo e integrarlo a `main` en menos de 24 horas.
- [ ] **Acceptance Criteria verificables en producción:** Se especifica cómo se comprobará la funcionalidad una vez desplegada (vía tests, logs o pruebas internas).
- [ ] **Feature Toggle definido:** Se establece si requiere toggle y se define su nombre técnico (ej: `feat_export_pdf`) con estado inicial en `OFF`.
- [ ] **Sin dependencias bloqueantes externas:** No depende de servicios, accesos o contratos externos pendientes de entrega.
- [ ] **Estrategia de validación acordada:** El equipo entiende qué pruebas automáticas mínimas (unitarias o integración) acompañarán el Pull Request.

---

## 5. Definition of Done (DoD) - Criterios de Finalización
Una historia o tarea se considera **DONE (Terminada)** únicamente cuando satisface:

### Criterios Técnicos
- [ ] Código escrito siguiendo los estándares de estilo del proyecto (aprobado por `ruff check .`).
- [ ] Pruebas unitarias e integración añadidas en `src/test.py` (ejecutadas con éxito en `pytest`).
- [ ] PR revisado y aprobado por un compañero.
- [ ] Merge realizado a la rama `main`.
- [ ] Pipeline de GitHub Actions ejecutado en verde (test + build de imagen Docker en GHCR).
- [ ] Despliegue completado a producción o imagen publicada y lista para correr.
- [ ] Feature Toggle registrado (ej. en ConfigCat o variable de entorno) si la función no es pública aún.

### Criterios de Negocio
- [ ] Criterios de aceptación verificados activando el Feature Flag para usuarios internos o de prueba.
- [ ] Telemetría o logs mínimos agregados para monitorear el uso o fallas de la nueva funcionalidad.

---

## 6. Planificación de Sprint Orientada a Flujo (TBD)

### Ordenamiento del Sprint Backlog
1. **Priorización tridimensional:** Los ítems se ordenan combinando **Valor de Negocio + Riesgo Técnico + Dependencias de Integración**.
2. **Regla de oro del primer día:** El primer ítem del Sprint Backlog debe poder integrarse a `main` **el Día 1 o 2 del Sprint** para destrabar el flujo temprano.
3. **Distribución por horizontes diarios:**
   * **Día 1 - 2:** Integraciones inmediatas de lógica base y esquemas de datos.
   * **Día 3 - 4:** Interfaces, endpoints y habilitación para usuarios beta con Feature Flag.
   * **Día 5+:** Telemetría, estabilización, pruebas de carga y rollout progresivo.
4. **Capacidad realista del equipo:** Se reserva un **30% de la capacidad** del sprint para absorber tiempos de code review, ejecuciones de CI y posibles interrupciones del pipeline (*Stop the Line*).

### Ejemplo de Sprint Goal Orientado a TBD
> *"Al final del sprint los usuarios podrán realizar y consultar proyecciones de interés compuesto y exportar sus datos básicos, aunque la generación avanzada en PDF y el cobro sigan detrás de un Feature Toggle."*

---

## 7. Técnicas de Sliceado Vertical Consensuadas
Cuando una historia excede el tamaño de 1 día de trabajo, el equipo aplica una de estas 4 técnicas:
1. **Slice por operación (CRUD):** Separar creación, consulta, edición y borrado en entregas independientes.
2. **Slice por regla de negocio:** Implementar primero el caso base o simplificado y luego añadir validaciones complejas en incrementos posteriores.
3. **Slice por experiencia de usuario (Camino feliz primero):** Desplegar primero el flujo principal sin excepciones sofisticadas; luego agregar manejo de casos borde.
4. **Slice por Feature Toggle (Esqueleto + Comportamiento):** Subir primero el contrato de API/modelo inactivo y luego conectar la UI gradualmente detrás del flag.

---

## 8. Adaptación de Artefactos y Ceremonias

| Ceremonia / Artefacto | Versión Tradicional | Adaptación TBD + CD |
| :--- | :--- | :--- |
| **Product Backlog** | Historias de usuario grandes de 1 a 2 semanas. | Historias rebanadas (*vertical slices*) con estrategia de Feature Flag y criterios validables en producción. |
| **Sprint Backlog** | Lista estática de tareas comprometidas para el sprint. | Flujo continuo de micro-tareas orientadas a integrarse a `main` diariamente (Día 1-2, Día 3-4, Día 5+). |
| **Incremento** | Paquete de software entregado al final de las 2 semanas. | **Cualquier commit en `main` que pase CI** es un incremento potencialmente puesto en producción. |
| **Daily Scrum** | "¿Qué hice ayer? ¿Qué haré hoy? ¿Qué me bloquea?" | **"¿Qué voy a integrar hoy a main y qué necesito para que sea seguro?"** |
| **Sprint Review** | Demostración en local o staging con datos simulados. | Demostración en producción real activando Feature Toggles ante los interesados y mostrando telemetría real. |
| **Sprint Retrospective** | Conversaciones generales sobre el proceso. | Inspección de la salud del pipeline, tiempo de ciclo de los PRs y frecuencia de integración a `main`. |

---

## 9. Acciones Concretas para el Próximo Sprint
1. **Filtro estricto de DoR:** Ninguna historia entra al Sprint Planning si requiere más de 1 día de trabajo para mergearse a `main`.
2. **Sprint Goal dual:** Redactar el objetivo del sprint declarando explícitamente qué funcionalidad será pública y qué quedará oculta tras un Feature Flag.
3. **Gestión de Toggles con ConfigCat:** Validar el toggle de multiplicación en el entorno de Render y asignar responsable y fecha de retiro.

## 10. Formato de Sprint Review

El equipo elige dos o tres incrementos integrados a `main`. El PO facilita el feedback, un desarrollador demuestra cada incremento en Render y los observadores registran cambios al formato. Dedicar un máximo de cinco minutos por incremento.

1. Describir el problema de usuario y el valor esperado.
2. Indicar quién tiene acceso y cuál es el estado del toggle.
3. Demostrar el incremento en Render. Si aplica, comprobar ON y OFF con usuarios de prueba.
4. Mostrar una métrica o evidencia disponible y preguntar al stakeholder si el resultado genera el valor esperado.
5. Registrar feedback, decisiones y próximos ítems en GitHub Projects.

## 11. Formato de Sprint Retrospective

Antes de la sesión, reunir ejecuciones fallidas del CI, duración promedio de los despliegues y rollbacks. Revisar integraciones diarias a `main`, ramas de más de 24 horas y uso o deuda de toggles. Medir el lead time desde el comienzo del trabajo hasta producción y preguntar si el incremento llegó a los usuarios. Registrar las métricas sin datos como pendientes.

En Miro, usar cuatro columnas: qué funcionó, qué generó fricción, qué rompió el flujo o generó miedo y acciones de mejora. Revisar qué impidió integrar a diario, cómo influyó el auto-deploy en la confianza, cuándo ayudaron los toggles y si se respetó el DoD. Elegir hasta tres acciones con responsable, fecha y criterio de cierre. Verificar su progreso en la siguiente retro.

## 12. Política de liberación segura

1. Integrar con el toggle apagado por defecto. Identificar responsable, criterio de éxito, criterio de reversión y fecha de retiro del toggle.
2. Validar el despliegue y comenzar con una cohorte interna. Si pasa la verificación, ampliar a un porcentaje acordado y finalmente al 100 % si se cumplen los criterios de avance.
3. Medir disponibilidad, errores e indicador de valor acordado durante 24 a 48 horas. Registrar resultados y la decisión de avanzar, mantener o revertir.
4. Ante el criterio de reversión, apagar el toggle y verificar la recuperación. Si persiste una falla del despliegue, revertir el despliegue y registrar el incidente.

El [guion y registro del Taller 6](docs/taller-6.md) recoge la práctica y el checklist de Fase 1.
