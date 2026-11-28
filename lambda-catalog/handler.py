import json
import os
import boto3
from datetime import datetime

# Cliente de EventBridge
eventbridge = boto3.client('events')
EVENT_BUS_NAME = os.getenv('EVENT_BUS_NAME', 'default')

# Base de datos en memoria (espacios de coworking)
spaces_db = [
    {
        "id": 1,
        "name": "Sala de Innovacion",
        "capacity": 8,
        "price_per_hour": 25.0,
        "location": "Piso 2 - Modulo A",
        "is_available": True
    },
    {
        "id": 2,
        "name": "Escritorio Flex",
        "capacity": 1,
        "price_per_hour": 8.0,
        "location": "Piso 1 - Open Space",
        "is_available": True
    },
    {
        "id": 3,
        "name": "Oficina Privada Ejecutiva",
        "capacity": 4,
        "price_per_hour": 35.0,
        "location": "Piso 3 - Suite 301",
        "is_available": True
    }
]

def make_response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type"
        },
        "body": json.dumps(body)
    }

def lambda_handler(event, context):
    print("Received event:", json.dumps(event))
    
    http_method = event.get('httpMethod', '')
    path = event.get('path', '')
    path_parameters = event.get('pathParameters') or {}
    
    # 1. Health check
    if path == '/health' or path.endswith('/health'):
        return make_response(200, {"status": "ok", "service": "lambda-catalog-service"})
    
    # 2. GET /spaces
    if http_method == 'GET' and (path == '/spaces' or path.endswith('/spaces')):
        return make_response(200, spaces_db)
    
    # 3. GET /spaces/{id}
    if http_method == 'GET' and 'space_id' in path_parameters:
        try:
            space_id = int(path_parameters['space_id'])
        except ValueError:
            return make_response(400, {"error": "Invalid space_id"})
            
        for space in spaces_db:
            if space["id"] == space_id:
                return make_response(200, space)
        return make_response(404, {"error": "Space not found"})
        
    # 4. PUT o POST /spaces/{id}/availability -> Cambiar disponibilidad y emitir evento
    if http_method in ['PUT', 'POST'] and ('availability' in path or 'space_id' in path_parameters):
        space_id_raw = path_parameters.get('space_id')
        if not space_id_raw and 'spaces/' in path:
            # Fallback parseo de URL
            parts = path.strip('/').split('/')
            if len(parts) >= 2 and parts[0] == 'spaces':
                space_id_raw = parts[1]
                
        try:
            space_id = int(space_id_raw)
        except (ValueError, TypeError):
            return make_response(400, {"error": "Invalid space_id"})
            
        body = {}
        if event.get('body'):
            try:
                body = json.loads(event['body'])
            except Exception:
                pass
                
        target_space = None
        for space in spaces_db:
            if space["id"] == space_id:
                target_space = space
                break
                
        if not target_space:
            return make_response(404, {"error": "Space not found"})
            
        # Actualizar disponibilidad (por defecto alterna si no se especifica)
        new_availability = body.get('is_available')
        if new_availability is None:
            new_availability = not target_space["is_available"]
            
        target_space["is_available"] = bool(new_availability)
        
        # Publicar evento en Amazon EventBridge (SpaceChanged)
        event_entry = {
            'Source': 'catalog.service',
            'DetailType': 'SpaceChanged',
            'Detail': json.dumps({
                'space_id': target_space['id'],
                'name': target_space['name'],
                'is_available': target_space['is_available'],
                'price_per_hour': target_space['price_per_hour'],
                'timestamp': datetime.utcnow().isoformat()
            }),
            'EventBusName': EVENT_BUS_NAME
        }
        
        try:
            print(f"Publishing event to EventBridge bus '{EVENT_BUS_NAME}':", event_entry)
            response = eventbridge.put_events(Entries=[event_entry])
            print("EventBridge response:", response)
        except Exception as e:
            print(f"Error publishing to EventBridge: {str(e)}")
            return make_response(500, {"error": f"Failed to publish event: {str(e)}", "space": target_space})
            
        return make_response(200, {
            "message": "Availability updated and SpaceChanged event published",
            "space": target_space
        })
        
    return make_response(404, {"error": "Route not found", "path": path, "method": http_method})
