# Informe de Chaos Engineering

## Test 1: Caída de servicio dependiente
- **Escenario**: Se detiene deliberadamente el contenedor `catalog-service` ejecutando `docker-compose stop catalog-service`, simulando un fallo de infraestructura, timeout extremo o caída no planificada del servicio dependiente mientras `orders-service` continúa en ejecución recibiendo peticiones (`POST /orders`).
- **Impacto**: 
  - La creación de nuevas órdenes no puede completarse debido a que `orders-service` depende de la información del catálogo para validar la existencia del espacio y obtener el precio horario.
  - Gracias al manejo de excepciones con `httpx.RequestError` en `orders-service`, el servicio no colapsa ni bloquea recursos indefinidamente; en su lugar, responde de forma resiliente con un código HTTP `503 Service Unavailable` y el detalle `"Catalog service unavailable"`.
  - Los endpoints independientes (como `/health` o `/orders` ya existentes) continúan operando normalmente.
- **Tiempo de detección**: Inmediato tras la conexión fallida (~0 a 2 segundos según la configuración del timeout del cliente HTTP).
- **Recuperación**: Se restablece el contenedor mediante `docker-compose start catalog-service`. Al cabo de unos segundos (tiempo de arranque de Uvicorn/FastAPI), las nuevas peticiones hacia `orders-service` vuelven a consultar exitosamente el catálogo y responden con HTTP `200 OK` sin requerir reinicio ni intervención sobre `orders-service`.

---

## Test 2: Cambio de contrato sin versionar
- **Escenario**: El equipo de `catalog-service` modifica el nombre del campo del precio en la respuesta JSON del endpoint `/spaces/{space_id}`, cambiando la clave `"price_per_hour"` por `"hourly_rate"`, sin previo aviso, sin deprecación gradual ni versionado de la API (ejemplo: pasando a `/v2/spaces/{id}`).
- **Impacto**: 
  - A nivel de red e infraestructura, ambos servicios se comunican sin errores aparentes (`catalog-service` retorna HTTP `200 OK`).
  - Sin embargo, a nivel de capa de aplicación, `orders-service` intenta acceder a `space_data["price_per_hour"]`, lo cual genera una excepción no capturada de tipo `KeyError: 'price_per_hour'`.
  - El cliente recibe un error HTTP `500 Internal Server Error`, impidiendo totalmente la concreción de órdenes de compra.
- **Causa raíz**: 
  - **Falta de versionado de API**: No se implementaron esquemas como `/api/v1` o versionado semántico en los encabezados/rutas.
  - **Acoplamiento estricto**: `orders-service` asume implícitamente la estructura del payload sin validación de esquemas flexible ni contratos compartidos.
  - **Ausencia de pruebas de contrato en el pipeline**: Falta de pruebas automatizadas entre consumidor y proveedor (Consumer-Driven Contract Testing) antes del despliegue en entornos productivos.
- **Solución propuesta**: 
  1. **Versionado de APIs**: Introducir versionado explícito en la URL (`/v1/spaces` y `/v2/spaces`) o mediante headers HTTP (`Accept: application/vnd.coworking.v1+json`).
  2. **Estrategia de deprecación y compatibilidad hacia atrás**: Mantener el campo antiguo (`price_per_hour`) durante un período de transición junto con el nuevo (`hourly_rate`), advirtiendo a los consumidores antes de removerlo.
  3. **Consumer-Driven Contract Testing (Pact / Schemathesis)**: Implementar contratos automatizados donde el consumidor define sus expectativas y el proveedor valida que sus cambios no rompen las dependencias existentes antes de desplegar.
  4. **Patrones de Resiliencia en el Consumidor**: Manejo defensivo en `orders-service` (validación con Pydantic del schema recibido, fallback a valor por defecto o lectura flexible con `space_data.get("price_per_hour", space_data.get("hourly_rate"))`).
