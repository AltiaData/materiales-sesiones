# Conservar evidencia de cada ensayo

Cada ensayo tiene una carpeta local `runs/<fechaUTC>`. Su contenido está excluido de Git; este README sí se versiona. El código, la configuración de ejemplo y las instrucciones viven en el repositorio. Los resultados, las respuestas del modelo y los identificadores del workspace permanecen locales.

## Registrar una ejecución desde la raíz del repositorio

Estos comandos PowerShell crean una carpeta nueva y anotan el commit utilizado. La marca UTC del directorio agrupa un ensayo; cada cliente genera además su propio `run_id` para localizar sus solicitudes.

```powershell
Set-Location 'C:\repos-garage\databricks-unity-gateway-demo'
$DemoPython = Join-Path $env:LOCALAPPDATA 'ALTIA\MallorcaUnityGateway\.venv\Scripts\python.exe'
$RunStamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ')
$RunDir = Join-Path (Get-Location) ('runs\' + $RunStamp)
New-Item -ItemType Directory -Path $RunDir -ErrorAction Stop | Out-Null
git rev-parse HEAD | Set-Content (Join-Path $RunDir 'commit.txt') -Encoding utf8
git status --short | Set-Content (Join-Path $RunDir 'working-tree.txt') -Encoding utf8
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
```

Si `git` no está en el PATH, sustituirlo por `& 'C:\Program Files\Git\cmd\git.exe'`. Antes de comparar resultados, revisar `working-tree.txt`: los cambios sin commit no están identificados completamente por el hash del commit.

Ensayo local, sin red:

```powershell
& $DemoPython .\demo_unity_gateway\revenue_demo.py --offline --output (Join-Path $RunDir 'revenue-offline.json')
if ($LASTEXITCODE -ne 0) { throw 'Falló Revenue offline' }
& $DemoPython .\demo_unity_gateway\atencion_demo.py --offline --request 'Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?' 2>&1 |
    Tee-Object -FilePath (Join-Path $RunDir 'atencion-offline.txt')
if ($LASTEXITCODE -ne 0) { throw 'Falló Atención offline' }
```

La comprobación de preparación siguiente requiere `azure-cli-user`. Ejecutarla solo en una sesión configurada en ese modo; no valida las identidades M2M:

```powershell
& $DemoPython .\demo_unity_gateway\comprobar_conexion.py --require-demo-resources --output (Join-Path $RunDir 'conexion.json')
if ($LASTEXITCODE -ne 0) { throw 'Faltan conexión o recursos para la demo' }
```

Con el workspace y los servicios preparados, ejecutar los clientes en una **nueva carpeta de ensayo**. Para demostrar separación entre asistentes, usar `oauth-m2m` y las identidades distintas descritas en el README principal:

```powershell
& $DemoPython .\demo_unity_gateway\revenue_demo.py --output (Join-Path $RunDir 'revenue.json')
if ($LASTEXITCODE -ne 0) { throw 'Falló Revenue' }
& $DemoPython .\demo_unity_gateway\atencion_demo.py --booking-id 900020001 --request 'Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?' 2>&1 |
    Tee-Object -FilePath (Join-Path $RunDir 'atencion-flexible.txt')
if ($LASTEXITCODE -ne 0) { throw 'Falló Atención' }
```

Los scripts con `--output` rechazan sobrescribir archivos existentes. Atención escribe texto en consola; no dispone de `--output`. Guardar también, en esta carpeta, las capturas y exportaciones del notebook de observabilidad cuando estén disponibles. Registrar modo de autenticación, servicios, intervalo UTC, resultado observado y cualquier demora; no copiar secretos ni tokens.

Para límites, usar `prueba_limites.py --output <archivo_nuevo>` solo tras preparar dos identidades M2M distintas y los límites del [recorrido principal](../README.md). Una ejecución offline, un HTTP 429 aislado o la mera existencia de un servicio no prueban por sí solos el gobierno completo.

## Evidencias conservadas del trabajo anterior

- `runs/historico/`: registros locales trasladados de la carpeta del evento.
- `demo_unity_gateway/evidencias/`: comprobación de conexión anterior al traslado; también excluida de Git.

Estos archivos no aparecen en un clon nuevo. Para compartir resultados en Git, preparar primero un resumen sin información del entorno en `docs/`, indicando fecha, commit y alcance de la prueba. No forzar la inclusión de `.env` ni de registros completos.
