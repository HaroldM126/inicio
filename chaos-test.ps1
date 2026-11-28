# Script de prueba de Chaos Engineering para PowerShell

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "         INICIANDO EXPERIMENTO DE CHAOS ENGINEERING       " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

Write-Host "`n[PASO 1] Primera peticion: catalogo en funcionamiento..." -ForegroundColor Yellow
try {
    $res1 = Invoke-RestMethod -Uri "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2" -Method Post
    Write-Host "Respuesta del servicio:"
    $res1 | ConvertTo-Json | Write-Host
    Write-Host "=> Observacion 1: Exito (200 OK) [CORRECTO]" -ForegroundColor Green
} catch {
    Write-Host "Fallo en peticion 1: $_" -ForegroundColor Red
}

Write-Host "`n----------------------------------------------------------"
Write-Host "[PASO 2] Inyectando fallo: Deteniendo catalog-service..." -ForegroundColor Yellow
Write-Host "----------------------------------------------------------"
docker-compose stop catalog-service
Start-Sleep -Seconds 2

Write-Host "Enviando peticion con catalogo caido..."
try {
    $res2 = Invoke-WebRequest -Uri "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2" -Method Post
    Write-Host "Codigo recibido: $($res2.StatusCode)"
} catch {
    $statusCode = $_.Exception.Response.StatusCode.value__
    $body = $_.ErrorDetails.Message
    Write-Host "Codigo HTTP recibido: $statusCode"
    Write-Host "Detalle: $body"
    if ($statusCode -eq 503) {
        Write-Host "=> Observacion 2: Error 503 'Catalog service unavailable' [CORRECTO]" -ForegroundColor Green
    } else {
        Write-Host "=> Observacion 2: Esperado 503, recibido: $statusCode" -ForegroundColor Red
    }
}

Write-Host "`n----------------------------------------------------------"
Write-Host "[PASO 3] Recuperacion: Reiniciando catalog-service..." -ForegroundColor Yellow
Write-Host "----------------------------------------------------------"
docker-compose start catalog-service
Write-Host "Esperando 5 segundos a que catalog-service inicie completamente..."
Start-Sleep -Seconds 5

Write-Host "Enviando peticion tras la recuperacion..."
try {
    $res3 = Invoke-RestMethod -Uri "http://localhost:8002/orders?space_id=1&user_email=test@example.com&hours=2" -Method Post
    Write-Host "Respuesta del servicio:"
    $res3 | ConvertTo-Json | Write-Host
    Write-Host "=> Observacion 3: Exito (200 OK) [CORRECTO]" -ForegroundColor Green
} catch {
    Write-Host "Fallo en peticion 3: $_" -ForegroundColor Red
}

Write-Host "`n==========================================================" -ForegroundColor Cyan
Write-Host "          EXPERIMENTO DE CAOS FINALIZADO                  " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
