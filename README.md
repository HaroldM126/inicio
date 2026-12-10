# Taller de Microservicios y Chaos Engineering: Coworking Spaces

Este repositorio contiene la implementación completa del taller de microservicios distribuidos con **FastAPI**, **Docker**, **Docker Compose** y experimentos de **Chaos Engineering**.

El [Taller 6 de Scrum, TBD y liberación segura](docs/taller-6.md) usa la calculadora de `src/` como servicio de demostración en Render. El [Playbook](SCRUM_TBD_PLAYBOOK.md) contiene los formatos de las ceremonias y la política de liberación.

---

## 🏛️ Arquitectura del Sistema

Los servicios interactúan dentro de una red aislada de Docker (`coworking-network`):

```
+--------------------------------+          +--------------------------------+
|  catalog-service (FastAPI)     |<--HTTP---|   orders-service (FastAPI)     |
|  Puerto: 8001                  |          |   Puerto: 8002                  |
+--------------------------------+          +--------------------------------+
               |                                            |
               +--------------------+  +--------------------+
                                    |  |
                           +--------------------+
                           |   Docker Network   |
                           | coworking-network  |
                           +--------------------+
```

---

## 📁 Estructura del Proyecto

```
coworking-workshop/
├── README.md
├── docker-compose.yml
├── chaos-test.sh
├── chaos-test.ps1
├── chaos-report.md
├── architecture-diagram.png
├── coworking.postman_collection.json
├── catalog-service/
│   ├── main.py
│   ├── requirements.txt
│   └── Dockerfile
└── orders-service/
    ├── main.py
    ├── requirements.txt
    └── Dockerfile
```

---

## 🚀 Guía de Laboratorios Paso a Paso

### LAB 1: `catalog-service` con FastAPI

Objetivo: Crear y exponer un catálogo de espacios de coworking vía HTTP.

1. **Instalación y ejecución local:**

   ```bash
   cd catalog-service
   pip install -r requirements.txt
   python main.py
   ```

2. **Pruebas de endpoints:**
   ```bash
   curl http://localhost:8001/health
   curl http://localhost:8001/spaces
   curl http://localhost:8001/spaces/1
   ```

---

### LAB 2: `orders-service` que consulta al catálogo

Objetivo: Crear el servicio de órdenes que consulta a `catalog-service` para validar disponibilidad y precio antes de emitir la orden.

1. **Instalación y ejecución local:**

   ```bash
   cd orders-service
   pip install -r requirements.txt
   python main.py
   ```

2. **Prueba local:**
   Asegúrate de que `catalog-service` esté corriendo en el puerto 8001 y que la variable de entorno `CATALOG_SERVICE_URL` apunte a `http://localhost:8001`.

---

### LAB 3: Docker Compose con red compartida

Objetivo: Orquestar ambos servicios en contenedores con networking interno.

1. **Construir y levantar los contenedores:**

   ```bash
   docker-compose up --build -d
   ```

2. **Probar el flujo completo:**
   - **Ver espacios disponibles:**
     ```bash
     curl http://localhost:8001/spaces
     ```
   - **Crear una orden (orders consulta a catalog):**
     ```bash
     curl -X POST "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2"
     ```
   - **Ver lista de órdenes registradas:**
     ```bash
     curl http://localhost:8002/orders
     ```

---

### LAB 4: Chaos Engineering - Apagar el catálogo

Objetivo: Simular y verificar la tolerancia a fallos ante la caída de un servicio dependiente.

1. **Ejecutar el script automatizado de chaos:**
   - En Linux / macOS / Git Bash:
     ```bash
     chmod +x chaos-test.sh
     ./chaos-test.sh
     ```
   - En Windows PowerShell:
     ```powershell
     .\chaos-test.ps1
     ```

2. **Resultados esperados:**
   - **Paso 1:** Con catálogo arriba -> `200 OK` y orden confirmada.
   - **Paso 2:** Con catálogo apagado (`docker-compose stop catalog-service`) -> `503 Service Unavailable` con mensaje `"Catalog service unavailable"`.
   - **Paso 3:** Con catálogo reiniciado (`docker-compose start catalog-service`) -> `200 OK` y recuperación automática sin reiniciar `orders-service`.

---

### LAB 5: Chaos Engineering - Cambiar el contrato sin avisar

Objetivo: Experimentar la rotura de integración debida a un cambio de contrato no versionado.

1. **Modificar `catalog-service/main.py`:**
   En los datos de `spaces_db`, cambiar el campo `"price_per_hour"` por `"hourly_rate"`:

   ```python
   # Antes:
   "price_per_hour": 25.0
   # Ahora:
   "hourly_rate": 25.0
   ```

2. **Reconstruir el servicio:**

   ```bash
   docker-compose up --build -d catalog-service
   sleep 5
   ```

3. **Intentar crear una orden:**

   ```bash
   curl -X POST "http://localhost:8002/orders?space_id=1&user_email=contract@test.com&hours=2"
   ```

   **Resultado:** Error HTTP 500 (`KeyError: 'price_per_hour'`), ya que `orders-service` esperaba el campo antiguo.

4. **Revisar el informe de Chaos Engineering:**
   Consulta [`chaos-report.md`](chaos-report.md) para el análisis post-mortem y estrategias de prevención (versionado semántico, testing de contratos con Pact, tolerancia de esquemas).

---

### LAB 6: Migración de `catalog-service` a Serverless (AWS Lambda + API Gateway + EventBridge)

Objetivo: Migrar el microservicio de catálogo a una arquitectura Serverless administrada que publica eventos en Amazon EventBridge ante cambios en la disponibilidad de espacios.

1. **Estructura del microservicio:**
   - Archivo: `lambda-catalog/handler.py`
   - Archivo: `lambda-catalog/requirements.txt` (`boto3==1.34.0`)
   - Infraestructura SAM: `template.yaml`

2. **Endpoints en vivo (Desplegados en AWS):**
   - Base URL: `https://k1h74jypdi.execute-api.us-east-2.amazonaws.com/Prod`
   - Health Check: `GET /health`
   - Catálogo de espacios: `GET /spaces`
   - Espacio por ID: `GET /spaces/{space_id}`
   - Modificar disponibilidad: `PUT /spaces/{space_id}/availability`

3. **Prueba rápida vía curl:**

   ```bash
   # Consultar espacios
   curl https://k1h74jypdi.execute-api.us-east-2.amazonaws.com/Prod/spaces

   # Cambiar disponibilidad (Publica evento SpaceChanged en EventBridge)
   curl.exe -X PUT "https://k1h74jypdi.execute-api.us-east-2.amazonaws.com/Prod/spaces/1/availability" -H "Content-Type: application/json" -d "{\"is_available\": false}"
   ```

---

### LAB 7: Consumer Lambda desacoplado vía SQS

Objetivo: Procesar eventos `SpaceChanged` asíncronamente desde una cola SQS y transmitirlos a `orders-service`.

python -c "import boto3; cw = boto3.client('logs', region_name='us-east-2'); lg = '/aws/lambda/coworking-serverless-ConsumerFunction-rv6Iv3LbR0J7'; s = cw.describe_log_streams(logGroupName=lg, orderBy='LastEventTime', descending=True)['logStreams'][0]['logStreamName']; [print(e['message'].strip()) for e in cw.get_log_events(logGroupName=lg, logStreamName=s)['events'] if 'Espacio modificado' in e['message'] or 'DetailType' in e['message']]"

1. **Flujo de la arquitectura:**
   `API Gateway (/spaces)` -> `Lambda catalog-fn` -> `EventBridge (SpaceChanged)` -> `SQS Queue (catalog-events)` -> `Lambda consumer-fn` -> `orders-service`

2. **Estructura:**
   - Archivo: `lambda-consumer/handler.py`
   - Cola SQS: `catalog-events-queue`
   - Event Bus: `coworking-events-bus`
   - Regla EventBridge: `space-changed-rule` (`source: catalog.service`, `detail-type: SpaceChanged`)

3. **Comandos de despliegue con AWS SAM:**

   ```bash
   # Compilar el proyecto SAM
   sam build

   # Desplegar en AWS (Región us-east-2)
   sam deploy --stack-name coworking-serverless --resolve-s3 --capabilities CAPABILITY_IAM --region us-east-2
   ```

---

### LAB 8: PostgreSQL en AWS RDS con SQLAlchemy + Alembic

Objetivo: Reemplazar el almacenamiento en memoria en `orders-service` por una base de datos relacional PostgreSQL (en AWS RDS o local) con control de versiones de esquema mediante Alembic.

1. **Arquitectura y Modelos:**
   - Archivo: `orders-service/database.py`
   - Tablas administradas:
     - `orders`: `id`, `space_id` (index), `user_email` (index), `hours`, `space_name`, `total_price`, `status` (`Enum: PENDING, CONFIRMED, CANCELLED`), `created_at`.
     - `users`: `id`, `email` (unique index), `full_name`, `created_at`.
   - **Manejo de conexiones (Pool & Retry):**
     - Pool configurado con `pool_size=10`, `max_overflow=20`, `pool_recycle=300`, `pool_pre_ping=True`.
     - Liveness checks con función `test_connection()` con reintentos exponenciales.

2. **Control de versiones de base de datos con Alembic:**
   - Archivos: `orders-service/alembic.ini`, `orders-service/alembic/env.py`
   - Migración inicial generada: `orders-service/alembic/versions/*_initial_schema.py`
   - **Comandos de migración:**
     ```bash
     cd orders-service

     # Inicializar (ya configurado)
     alembic init alembic

     # Generar nueva migración automática
     alembic revision --autogenerate -m "initial schema"

     # Aplicar migraciones al esquema de PostgreSQL
     alembic upgrade head
     ```

3. **Prueba de endpoints de `orders-service`:**
   ```bash
   # Health check con verificación de estado de la base de datos
   curl http://localhost:8002/health

   # Crear una orden (persiste en PostgreSQL y emite evento a analytics-service)
   curl -X POST "http://localhost:8002/orders?space_id=1&user_email=ana@empresa.com&hours=3"

   # Consultar órdenes persistidas
   curl http://localhost:8002/orders
   ```

---

### LAB 9: MongoDB Atlas para Analytics de Uso

Objetivo: Crear el microservicio `analytics-service` para almacenar telemetría y métricas de uso flexibles en una base de datos NoSQL MongoDB Atlas con agregaciones en tiempo real.

1. **Arquitectura y Componentes:**
   - Microservicio: `analytics-service` (Puerto: 8003)
   - Archivo: `analytics-service/mongodb_client.py`
   - Colecciones e Índices:
     - `order_events`: Índices en `event_type`, `created_at`, `payload.space_id`, `payload.user_email` e índice compuesto `(payload.space_id, created_at)`.
     - `system_logs`: Índices en `service`, `level`, `timestamp`.
   - **Connection Pool & Resiliencia:**
     - Pool configurado con `maxPoolSize=50`, `minPoolSize=5`, `maxIdleTimeMS=45000`, `serverSelectionTimeoutMS=5000`, `retryWrites=True`.
     - Reintentos exponenciales automáticos ante desconexiones transitorias.

2. **Queries y Agregaciones de Analytics:**
   - `GET /analytics/top-spaces`: Pipeline `$match -> $group -> $sort -> $limit` para calcular espacios más reservados y facturación.
   - `GET /analytics/revenue`: Tendencia de facturación diaria acumulada agrupada por fecha (`$dateToString`).
   - `GET /analytics/users`: Segmentación y consumo total por usuario (`total_spent`, `total_hours`).
   - `GET /analytics/kpis`: Métricas consolidadas (Total órdenes, Facturación global, Horas reservadas, Usuarios únicos).

3. **Pruebas de endpoints de `analytics-service`:**
   ```bash
   # Health check de MongoDB Atlas
   curl http://localhost:8003/health

   # Consultar espacios más reservados
   curl http://localhost:8003/analytics/top-spaces

   # Consultar KPIs de la plataforma
   curl http://localhost:8003/analytics/kpis

   # Consultar actividad de usuarios
   curl http://localhost:8003/analytics/users
   ```

---

## 🛠️ Comandos de Debugging Útiles

```bash
# Ver logs en tiempo real
docker-compose logs -f

# Ver logs de un servicio específico
docker-compose logs -f orders-service

# Ver estado de los contenedores
docker-compose ps

# Acceder al shell de un contenedor
docker-compose exec orders-service /bin/sh

# Listar redes Docker
docker network ls

# Inspeccionar la red del proyecto
docker network inspect coworking_coworking-network

# Probar conectividad interna entre contenedores
docker-compose exec orders-service ping catalog-service

# Reconstruir imágenes sin caché
docker-compose build --no-cache

# Detener y eliminar los contenedores y redes
docker-compose down
```
