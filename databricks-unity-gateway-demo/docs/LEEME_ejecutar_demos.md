# Ejecutar las demos de Revenue y Atención
**Revisado el 30/11/2026:** datos y servicios desplegados; Revenue en Databricks Apps y Atención en Foundry mediante un adaptador MCP. Para presentar, usar el [paso a paso de todas las demos](Paso_a_paso_todas_las_demos.md). Este documento conserva el procedimiento de preparación y ejecución de los clientes locales; los [resultados verificados](Despliegue_Azure_verificado.md) describen el despliegue vigente.

Los notebooks están en [notebooks](../notebooks); los clientes externos y el servidor MCP están en [demo_unity_gateway](../demo_unity_gateway). El escenario utiliza hoteles y reservas ficticios. **Las llamadas reales requieren un workspace configurado; los archivos versionados no incorporan credenciales.**

**Directorio de trabajo:** todos los comandos PowerShell de este documento se ejecutan desde la raíz de `databricks-unity-gateway-demo`, no desde `docs` ni desde `demo_unity_gateway`. En la instalación local trasladada:

~~~powershell
Set-Location -LiteralPath 'C:\repos-altiadata\materiales-sesiones\databricks-unity-gateway-demo'
~~~

Si se clona en otra ubicación, sustituir únicamente esa ruta. Las evidencias nuevas se guardan en `runs/`, fuera del contenido versionado.

## 1. Preparar los datos en Databricks
Importar estos notebooks desde Workspace > Import, conservando el orden. Usar notebook serverless compatible con Unity Catalog, o el cómputo indicado en la [guía de despliegue](Guia_despliegue_Databricks_Unity_Gateway.md).

| Archivo | Cuándo ejecutarlo | Resultado |
|---|---|---|
| [00_instalar_modelo_hotelero.ipynb](../notebooks/00_instalar_modelo_hotelero.ipynb) | Solo si aún no se instaló el MVM en el catálogo de demo. | Instalador oficial adaptado, versión fijada, muestras sin LLM. Se detiene si encuentra objetos de dominio. |
| [01_cargar_datos_demo.ipynb](../notebooks/01_cargar_datos_demo.ipynb) | Después de instalar y revisar sus logs. | Carga por MERGE: 444 reservas Revenue, 2 Atención, 6 políticas, 6 planes y 42 registros de rendimiento. |
| [02_publicar_vistas_demo.ipynb](../notebooks/02_publicar_vistas_demo.ipynb) | Después de cargar los datos. | Publica las tres vistas y valida relaciones, fechas, recuentos y totales. |
| [03_observar_uso_y_costes.ipynb](../notebooks/03_observar_uso_y_costes.ipynb) | Después del ensayo, con permisos de operador. | Consulta llamadas a modelos, MCP y estimación de coste a precio de lista. |

El catálogo propuesto es `mallorca_hospitality`. Precrearlo y conceder los permisos de la guía antes del 00. Los notebooks no conceden permisos automáticamente. El 01 conserva las muestras originales; sus comprobaciones y las vistas filtran los registros propios del evento. Se puede repetir la carga 01; **no repetir el instalador 00 sobre datos ya preparados**.

El 00 conserva código Databricks del commit `86ec898750bde396548c19b798237899a7b8cfd6`, con aviso de modificaciones y [licencia](../demo_unity_gateway/vendor/LICENSE.md) / [atribución](../demo_unity_gateway/vendor/NOTICE.md). Los demás notebooks son específicos del recorrido.

## 2. Crear los servicios y conceder acceso
Seguir las secciones 3, 6 y 8 de la guía antes de ejecutar los clientes online:

| Identidad | Acceso |
|---|---|
| Revenue | `EXECUTE` en `mallorca_hospitality.ai.revenue_llm`; `SELECT` sobre `booking_weekly` y `performance_daily`; uso de padres; `CAN USE` en el warehouse. |
| Atención | `EXECUTE` en `atencion_llm` y `condiciones_mcp`; uso de catálogo/esquema. No necesita SQL directo ni `USE CONNECTION`. |
| Backend MCP | `SELECT` sobre `booking_conditions`; uso de padres y `CAN USE` en el warehouse. |

Usar un principal distinto por identidad. Revenue consume SQL por Statement Execution API y el modelo por Unity Gateway. Atención consume MCP y modelo por Unity Gateway; el backend MCP accede al warehouse con su propio principal. El Gateway gobierna las llamadas que utilizan sus rutas, no todas las conexiones de cualquier agente.

## 3. Preparar Python en el equipo de las demos
Recomendado: Python 3.12. Desde la raíz del repositorio, ejecutar:

~~~powershell
.\demo_unity_gateway\preparar_entorno.ps1 -WithTests
$DemoPython = Join-Path $env:LOCALAPPDATA 'ALTIA\MallorcaUnityGateway\.venv\Scripts\python.exe'
~~~

El script usa el lanzador `py -3.12`; si Python está instalado en otra ubicación, indicar `-PythonExecutable 'C:\ruta\python.exe'`. Crea el entorno en `%LOCALAPPDATA%`, fuera del repositorio, instala las dependencias y comprueba compatibilidad. No activa el entorno ni cambia la política de ejecución de PowerShell.

Alternativa con Python 3.12, si no se ejecutan scripts PowerShell:

~~~powershell
py -3.12 -m venv "$env:LOCALAPPDATA\ALTIA\MallorcaUnityGateway\.venv"
$DemoPython = Join-Path $env:LOCALAPPDATA 'ALTIA\MallorcaUnityGateway\.venv\Scripts\python.exe'
& $DemoPython -m pip install -r .\demo_unity_gateway\requirements-dev.txt
& $DemoPython -m pip check
~~~

[requirements.txt](../demo_unity_gateway/requirements.txt) fija las dependencias directas. [requirements-lock-windows-py312.txt](../demo_unity_gateway/requirements-lock-windows-py312.txt) conserva todas las versiones resueltas en la validación de Windows/Python 3.12. En Linux usar `demo_unity_gateway/requirements.txt`, no ese lock de Windows.

## 4. Configurar las identidades sin mezclar sus secretos
Consultar [la plantilla de variables](../demo_unity_gateway/.env.example). Los scripts leen variables del proceso y, opcionalmente, un archivo `demo_unity_gateway/.env` junto a los scripts; las variables del proceso tienen prioridad.

El repositorio se ha trasladado fuera de OneDrive. Versionar únicamente la plantilla de variables e inyectar los secretos desde el gestor corporativo o la terminal del ensayo. El archivo `.gitignore` excluye la configuración local y las evidencias; estas no se distribuyen al clonar el repositorio. Si se copia el proyecto a una carpeta sincronizada, `.gitignore` no impide esa sincronización.

| Bloque | Variables |
|---|---|
| Revenue | `REVENUE_DB_HOST`, `REVENUE_DB_CLIENT_ID`, `REVENUE_DB_CLIENT_SECRET`, `REVENUE_SQL_WAREHOUSE_ID`, `REVENUE_MODEL_SERVICE`. |
| Atención | `AGENT_DB_HOST`, `AGENT_DB_CLIENT_ID`, `AGENT_DB_CLIENT_SECRET`, `MCP_SERVICE_NAME`, `ATENCION_MODEL_SERVICE`, `DEMO_BOOKING_ID`. |
| Backend MCP | `BACKEND_DB_HOST`, `BACKEND_DB_CLIENT_ID`, `BACKEND_DB_CLIENT_SECRET`, `BACKEND_SQL_HTTP_PATH`, `BOOKING_CATALOG`, `MCP_PUBLIC_HOST`, `MCP_BIND_HOST`. |

Los hosts son orígenes HTTPS del workspace, sin rutas. El ID de warehouse es distinto del HTTP path. No usar un PAT como secreto OAuth. Los clientes piden los scopes necesarios y renuevan el token mediante el SDK.

Reservas del escenario:
- **Flexible:** `900020001`, confirmación `MBM-ATT-0001`.
- **Restrictiva:** `900020002`, confirmación `MBM-ATT-0002`.

## 5. Comprobar los clientes sin conexión
Desde la raíz del repositorio:

~~~powershell
& $DemoPython .\demo_unity_gateway\revenue_demo.py --offline
& $DemoPython .\demo_unity_gateway\atencion_demo.py --offline --request 'Quiero retrasar dos días mi llegada.'
& $DemoPython .\demo_unity_gateway\check_booking_mcp.py --offline
& $DemoPython .\demo_unity_gateway\booking_mcp.py --offline
& $DemoPython .\demo_unity_gateway\prueba_limites.py --offline
~~~

Estos modos muestran contratos y solicitudes con datos sintéticos locales. **No consultan Databricks, no llaman al modelo y no generan respuestas simuladas que puedan confundirse con una ejecución real.** No validan permisos ni conectividad.

## 6. Ejecutar Revenue
Con las vistas y permisos preparados:

~~~powershell
& $DemoPython .\demo_unity_gateway\revenue_demo.py --output .\runs\revenue_ensayo_01.json
~~~

Realiza dos consultas fijas, verifica 12 agregados de reservas y 6 de rendimiento, y envía el contexto validado a `revenue_llm`. Muestra respuesta, fecha, servicio, run_id e identificadores disponibles. El archivo de salida debe ser nuevo: no sobrescribe una evidencia anterior.

Resultado esperado del escenario: reservas captadas 220 → 224; valor reservado 132.000 → 134.400 EUR. Por separado, Bahía pasa del 80 % al 70 % de ocupación y de 112.000 a 98.000 EUR de ingreso semanal realizado. No confundir las estancias futuras de las reservas con el rendimiento de esas dos semanas.

Si falta una fila, hay truncación, cambia el esquema o fallan los totales, el cliente se detiene antes de pedir un análisis. Las causas de las variaciones no están demostradas por estos datos.

## 7. Publicar el MCP y ejecutar Atención
En el alojamiento externo instalar `demo_unity_gateway/requirements.txt`, configurar las variables **del backend** y arrancar desde la raíz de la copia del repositorio:

~~~powershell
& $DemoPython .\demo_unity_gateway\booking_mcp.py
~~~

El backend escucha por defecto en `127.0.0.1:8000/mcp`. Necesita un proxy HTTPS con autenticación bearer dedicado, accesible desde Databricks. Proxy y backend deben compartir host/espacio de red en ese modo; para separarlos, configurar una IPv4 privada concreta y restringir acceso. No usar la URL localhost del portátil como destino de Gateway.

Seguir [las instrucciones de publicación](../demo_unity_gateway/proxy/README.md) y el [anexo MCP](Anexo_MCP_externo_Unity_Gateway.md) para registrar la conexión HTTP, crear `condiciones_mcp`, seleccionar solo `get_booking_conditions` y conceder ejecución a Atención. El token del proxy, el secreto OAuth del backend y el de Atención son credenciales distintas.

Con el servicio registrado, probar primero la herramienta:

~~~powershell
& $DemoPython .\demo_unity_gateway\check_booking_mcp.py --booking-id 900020001
~~~

Después ejecutar los dos casos completos:

~~~powershell
& $DemoPython .\demo_unity_gateway\atencion_demo.py --booking-id 900020001 --request 'Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?'
& $DemoPython .\demo_unity_gateway\atencion_demo.py --booking-id 900020002 --request 'Quiero cambiar las fechas de mi estancia. ¿Puedo hacerlo?'
~~~

La aplicación consulta MCP por Gateway, valida el resultado y pide el borrador al modelo. No comprueba disponibilidad ni calcula la diferencia final de precio; no modifica la reserva. La reserva restrictiva debe mostrar la política recuperada, no deducir que cualquier tarifa no reembolsable prohíbe cambios.

Prueba negativa: usar un ID inexistente. Debe fallar la herramienta y no llamarse al modelo.

~~~powershell
& $DemoPython .\demo_unity_gateway\atencion_demo.py --booking-id 999999999 --request 'Quiero cambiar las fechas.'
~~~

## 8. Ensayar límites y observabilidad
Primero configurar el límite de Revenue y el presupuesto siguiendo la sección 9 de la guía. `prueba_limites.py` **no cambia ningún control**.

~~~powershell
& $DemoPython .\demo_unity_gateway\prueba_limites.py --output .\runs\limites_ensayo_01.json
~~~

Envía como máximo 12 solicitudes pequeñas entre las dos identidades, sin reintentos automáticos; deja de iniciar llamadas al superar su ventana de 55 segundos. Los timeouts HTTP son por operación/inactividad y OAuth puede prolongar el cierre. Detiene el ensayo antes cuando ha observado un 429 de Revenue y una respuesta posterior correcta de Atención. Un 429 también puede venir del proveedor: contrastarlo con la configuración y los registros. No garantiza un rechazo exactamente en la cuarta llamada.

El script devuelve código 0 si observa esa secuencia; 2 si la evidencia no se ha obtenido o falla otra comprobación. No volver a lanzarlo repetidamente durante el directo.

Después ejecutar el notebook 03 con workspace ID e intervalo UTC. Los clientes añaden `event=mallorca_demo`, `agent` y un run_id local. La persistencia de etiquetas MCP debe verificarse en el ensayo; no equivalen a una traza distribuida. Preparar E1/E2/E3 con antelación por el retraso de las tablas de sistema.

## 9. Repetir las comprobaciones locales
Desde la raíz del repositorio:

~~~powershell
& $DemoPython -m unittest discover -s .\demo_unity_gateway\tests -v
~~~

Las pruebas usan respuestas controladas y datos sintéticos. Verifican generación, contratos, errores y lógica de los clientes. Para completar la aceptación real: ejecutar 00 si procede, 01 y 02 en Databricks; probar Revenue, MCP y Atención con las tres identidades; revisar uso, límites y registros.

**Estado de entrega actualizado:** los datos, servicios y agentes están desplegados y existen ensayos remotos fechados. Consultar el [informe de despliegue](Despliegue_Azure_verificado.md) y el [estado operativo más reciente](Ejecucion_real_Codex.md); los modos offline de este documento no acreditan por sí solos el funcionamiento remoto.
