#!/usr/bin/env bash

# Script de prueba de Chaos Engineering
# Simula la caida y recuperacion del servicio de catalogo

echo "=========================================================="
echo "         INICIANDO EXPERIMENTO DE CHAOS ENGINEERING       "
echo "=========================================================="

echo ""
echo "[PASO 1] Primera peticion: catalogo en funcionamiento..."
RES1=$(curl -s -w "\nHTTP_STATUS:%{http_code}" -X POST "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2")
HTTP_CODE1=$(echo "$RES1" | grep "HTTP_STATUS" | cut -d: -f2)
BODY1=$(echo "$RES1" | grep -v "HTTP_STATUS")

echo "Respuesta del servicio:"
echo "$BODY1"
echo "Codigo HTTP recibido: $HTTP_CODE1"

if [ "$HTTP_CODE1" -eq 200 ]; then
    echo "=> Observacion 1: Exito (200 OK) [CORRECTO]"
else
    echo "=> Observacion 1: Esperado 200, recibido: $HTTP_CODE1"
fi

echo ""
echo "----------------------------------------------------------"
echo "[PASO 2] Inyectando fallo: Deteniendo catalog-service..."
echo "----------------------------------------------------------"
docker-compose stop catalog-service
sleep 2

echo "Enviando peticion con catalogo caido..."
RES2=$(curl -s -w "\nHTTP_STATUS:%{http_code}" -X POST "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2")
HTTP_CODE2=$(echo "$RES2" | grep "HTTP_STATUS" | cut -d: -f2)
BODY2=$(echo "$RES2" | grep -v "HTTP_STATUS")

echo "Respuesta del servicio:"
echo "$BODY2"
echo "Codigo HTTP recibido: $HTTP_CODE2"

if [ "$HTTP_CODE2" -eq 503 ]; then
    echo "=> Observacion 2: Error 503 'Catalog service unavailable' [CORRECTO]"
else
    echo "=> Observacion 2: Esperado 503, recibido: $HTTP_CODE2"
fi

echo ""
echo "----------------------------------------------------------"
echo "[PASO 3] Recuperacion: Reiniciando catalog-service..."
echo "----------------------------------------------------------"
docker-compose start catalog-service
echo "Esperando 5 segundos a que catalog-service inicie completamente..."
sleep 5

echo "Enviando peticion tras la recuperacion..."
RES3=$(curl -s -w "\nHTTP_STATUS:%{http_code}" -X POST "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2")
HTTP_CODE3=$(echo "$RES3" | grep "HTTP_STATUS" | cut -d: -f2)
BODY3=$(echo "$RES3" | grep -v "HTTP_STATUS")

echo "Respuesta del servicio:"
echo "$BODY3"
echo "Codigo HTTP recibido: $HTTP_CODE3"

if [ "$HTTP_CODE3" -eq 200 ]; then
    echo "=> Observacion 3: Exito (200 OK) [CORRECTO]"
else
    echo "=> Observacion 3: Esperado 200, recibido: $HTTP_CODE3"
fi

echo ""
echo "=========================================================="
echo "          EXPERIMENTO DE CAOS FINALIZADO CON EXITO        "
echo "=========================================================="
