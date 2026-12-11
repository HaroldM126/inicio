# Taller 6 de Sprint Review, Retrospective y liberación segura

## Preparación y cierre de Fase 1

Marcar cada punto con un enlace, fecha o resultado verificable.

- [ ] Talleres 1, 2 y 3 completados.
- [ ] GitHub Projects disponible y protección de `main` comprobada.
- [ ] CI verde y despliegue automático del mismo commit comprobado en Render.
- [ ] ConfigCat configurado y toggle probado en Render.
- [ ] Definition of Done revisado y ratificado por el equipo.
- [ ] Playbook 3.0 acordado por el equipo.

## Configuración de Render y ConfigCat

1. Crear el flag booleano `calculatorMultiply` en ConfigCat, con valor predeterminado OFF. Copiar la SDK Key del entorno elegido.
2. En Render, conectar el repositorio GitHub y aplicar el Blueprint `render.yaml`. Introducir `CONFIGCAT_SDK_KEY` como variable del servicio. El Blueprint espera a que pasen los checks de la rama `main`. Registrar el commit desplegado y comprobar que `/health` devuelve 200.
3. Probar con dos identificadores ficticios y estables, `taller6-interno` y `taller6-control`. Son identificadores de demostración que el cliente puede proporcionar. Para una futura funcionalidad restringida, la aplicación debe obtener el identificador de la sesión autenticada.

Referencias de configuración: [Render](https://render.com/docs/blueprint-spec) y [SDK de ConfigCat para Python](https://configcat.com/docs/sdk-reference/python/).

## Sprint Review

Usar un timer de cinco minutos por incremento y pedir feedback al PO o stakeholder. El desarrollador demuestra, el PO facilita y los observadores registran mejoras del formato.

| Incremento y necesidad | Alcance y demo | Evidencia disponible | Feedback y decisión |
|---|---|---|---|
| Suma para combinar cantidades | Público · `/add?a=2&b=3` | Resultado esperado: 5 | Pendiente |
| Resta para calcular diferencias | Público · `/subtract?a=5&b=2` | Resultado esperado: 3 | Pendiente |
| Multiplicación para calcular cantidades repetidas | Toggle · `/multiply?a=6&b=7&demo_id=taller6-interno` | OFF: HTTP 404. ON: HTTP 200 con resultado 42. | Pendiente |

Registrar fecha, participantes, enlace a Render, commit, «¿Esto genera el valor esperado?» y los ajustes acordados del formato. Añadir el feedback y las decisiones al tablero de GitHub Projects.

## Sprint Retrospective

Completar con datos del sprint. GitHub Actions aporta los resultados de CI, Render los tiempos y rollbacks de deploy, GitHub los datos de ramas y merges, y GitHub Projects la fecha de inicio de cada incremento.

| Dimensión | Datos a recoger | Resultado del sprint |
|---|---|---|
| Pipeline | Fallas de CI, despliegue promedio y rollbacks | Pendiente |
| TBD | Integraciones diarias, ramas de más de 24 h, flags usados y flags por retirar | Pendiente |
| Valor | Lead time desde inicio hasta producción y evidencia de uso o feedback | Pendiente |

Completar en Miro las columnas de aciertos, fricciones, interrupciones y acciones. Registrar hasta tres acciones acordadas y comprobar su avance en la próxima retro.

| Acción | Responsable | Fecha | Criterio de cierre |
|---|---|---|---|
| Pendiente de acordar | | | |

## Liberación controlada de multiplicación

1. Con el toggle OFF, comprobar HTTP 404 para ambos identificadores y 200 en `/health`. Guardar el resultado y la hora.
2. Añadir en ConfigCat una regla de ON solo para `taller6-interno`. Esperar la actualización del SDK y repetir ambos casos sin redesplegar. El interno debe recibir 200 con 42 y el control debe seguir en 404.
3. Si pasan las pruebas internas, la propuesta para el ejercicio es habilitar al 20 % de los identificadores de demo mediante una regla porcentual, conservando la regla interna. Usar identificadores ficticios estables y probar una muestra de ambas variantes. El 20 % es una asignación esperada sobre un conjunto amplio.
4. Durante 24–48 horas, registrar a la activación, a las 24 h y al cierre el estado de `/health`, los 5xx en `/multiply` y los usos exitosos. Los logs de Render incluyen ruta y estado HTTP. Propuesta para avanzar al 100 %: al menos diez multiplicaciones exitosas verificadas, cero 5xx atribuibles a la función y respuesta correcta en todas las comprobaciones de control. Si falta muestra, mantener la etapa. Si hay un 5xx atribuible, un cálculo errado o acceso fuera de la cohorte, apagar el toggle y quitar las reglas de activación. Volver a comprobar 404 en multiplicación y 200 en salud.

### Cómo mostrar el reparto porcentual en Render

1. En el entorno de ConfigCat conectado a Render, añade las opciones de porcentaje de `calculatorMultiply` por `Identifier` y guarda 20 % ON y 80 % OFF.
2. En la [vista de la calculadora](https://inicio-calculator.onrender.com/), abre **Liberación por porcentaje → Probar 30 usuarios**. Guarda una captura del 20/80 configurado y otra de la muestra con sus respuestas HTTP. El 20 % es el objetivo. La vista calcula el porcentaje observado entre las respuestas válidas y cuenta los errores por separado.
3. Para documentar el rollback, quita las opciones porcentuales y las reglas internas de activación en ConfigCat, y deja el valor predeterminado en OFF. Ejecuta la misma muestra otra vez. La evidencia esperada es 0 ON, 30 OFF y 0 errores.

| Etapa | Hora y responsable | Evidencia y métricas | Decisión |
|---|---|---|---|
| Interna | Pendiente | Pendiente | Pendiente |
| 20 % | Pendiente | Pendiente | Pendiente |
| Revisión a las 24–48 h | Pendiente | Pendiente | Pendiente |

La simulación local prueba OFF, activación interna, control y rollback con la misma aplicación HTTP y un evaluador de prueba:

```powershell
python -m unittest discover -s src -p test_release.py -v
```

### Evidencia local del 10 de diciembre de 2026

- Pasaron las tres pruebas del Taller 6 y las dos pruebas originales de la calculadora.
- En el servidor HTTP local, salud, suma y resta devolvieron 200. Multiplicación devolvió 404 con el toggle apagado.
- En la simulación, la cohorte interna obtuvo 42 con el toggle ON. El control conservó HTTP 404. Tras revertir, la cohorte interna volvió a recibir HTTP 404.

Al cerrar, acordar qué cambia en la próxima Sprint Review y Retrospective y registrar el acuerdo en el Playbook.
