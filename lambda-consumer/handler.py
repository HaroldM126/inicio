import json
import os
import boto3
from datetime import datetime
import urllib.request
import urllib.error

ORDERS_SERVICE_URL = os.getenv("ORDERS_SERVICE_URL", "")

def notify_orders_service(event_detail):
    """
    Notifica a orders-service a traves de HTTP POST
    """
    if not ORDERS_SERVICE_URL:
        print("ORDERS_SERVICE_URL no esta configurado. Omitiendo llamada HTTP.")
        return False
        
    endpoint = f"{ORDERS_SERVICE_URL.rstrip('/')}/catalog-events"
    data = json.dumps(event_detail).encode('utf-8')
    req = urllib.request.Request(
        endpoint,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    
    try:
        print(f"Enviando notificacion a orders-service en {endpoint}...")
        with urllib.request.urlopen(req, timeout=5) as response:
            status = response.status
            body = response.read().decode('utf-8')
            print(f"Respuesta de orders-service (HTTP {status}): {body}")
            return True
    except urllib.error.URLError as e:
        print(f"Error conectando a orders-service ({endpoint}): {str(e)}")
        return False

def lambda_handler(event, context):
    """
    Manejador de eventos provenientes de SQS (EventBridge SpaceChanged events)
    """
    print(f"[{datetime.utcnow().isoformat()}] Consumer Lambda invocada.")
    print("Payload recibido:", json.dumps(event))
    
    records = event.get('Records', [])
    processed_count = 0
    
    for record in records:
        message_id = record.get('messageId')
        raw_body = record.get('body', '{}')
        
        try:
            body = json.loads(raw_body)
        except json.JSONDecodeError:
            print(f"Error decodificando cuerpo del mensaje {message_id}: {raw_body}")
            continue
            
        detail_type = body.get('detail-type')
        source = body.get('source')
        detail = body.get('detail', {})
        
        print(f"--- Procesando Mensaje SQS: {message_id} ---")
        print(f"Source: {source} | DetailType: {detail_type}")
        print("Detalle del evento:", json.dumps(detail))
        
        if detail_type == 'SpaceChanged':
            space_id = detail.get('space_id')
            space_name = detail.get('name')
            is_available = detail.get('is_available')
            print(f"-> Espacio modificado: ID={space_id}, Nombre='{space_name}', Disponible={is_available}")
            
            # Notificar al microservicio orders-service
            notify_orders_service(detail)
            processed_count += 1
        else:
            print(f"Tipo de evento no manejado o desconocido: {detail_type}")
            
    return {
        "statusCode": 200,
        "body": json.dumps({
            "message": f"Procesados {processed_count} eventos exitosamente",
            "total_records": len(records)
        })
    }
