# Demo 2 · Del informe a una aplicación con escenarios

## Resultado esperado

Una Fabric App nativa consulta el modelo Power BI anterior, calcula sensibilidades y crea registros en su servicio Data. La recarga de la página vuelve a leer esos registros. Los cálculos de Snowflake no se modifican.

La app integrada está [publicada aquí](https://civic-terra-1525a15f92-westeurope.webapp.fabricapps.net), en `ws-mvp-trial`. El recorrido principal ya se comprobó el 22/11/2026; consulta `docs/VALIDACION.md` para distinguir las comprobaciones realizadas de las pendientes.

## Preparación

1. Publicar y verificar el modelo del primer recorrido.
2. Completar workspace ID/nombre y semantic model ID en `.env` raíz.
3. Confirmar capacidad, región soportada, habilitación de Fabric Apps, acceso a la app y permisos Read/Build sobre el modelo. Confirmar Execute Queries en el tenant.
4. Ejecutar `scripts/Initialize-FabricApp.ps1` primero en modo plan y luego con `-Execute`.
5. Instalar las versiones de paquetes que indique el CLI. No sustituirlas por versiones inventadas en una receta.

La plantilla oficial `dataapp` se crea en `apps/fabric/generated/liquidity-app`. Esta carpeta ya contiene la integración: no repetir el inicializador sobre ella. El CLI normalizó el conector a `liquiditymodel`. Se generó con `create-rayfin@2.0.1` y resolvió Rayfin 2.0.0; conserva el lock y las instrucciones oficiales del scaffold durante el ensayo.

## Qué integrar

| Archivo de referencia | Uso |
|---|---|
| `feature/Scenario.ts` | Entidad create/read limitada al propietario |
| `feature/contracts.ts` | Tipos públicos de registros y contexto |
| `feature/client.example.ts` | Receta del cliente unificado; ajustar imports a las rutas reales del scaffold |
| `feature/domain.mjs` | Validación y cálculo exacto con enteros de escala fija |
| `feature/query.mjs` | DAX fijo sobre Forecast; ejecución y horizonte validados |
| `feature/service.mjs` | Lectura del modelo, creación, reintento y confirmación de persistencia |
| `feature/mount.mjs` y `styles.css` | Pantalla de escenarios ALTIA |

Los módulos de `feature/` son referencias, no un SDK. La integración real usa `src/lib/rayfin-client.ts` con `RayfinClient.create`, Data y el registro oficial de conectores, y `src/components/liquidity-workbench.tsx` para React. El ejemplo histórico `client.example.ts` no se importa. La entidad está registrada en `rayfin/data/schema.ts`; `rayfin/tsconfig.json` compila el esquema necesario para el despliegue.

La API y clave publicable, más workspace, item, portal y tenant de la app, se sincronizan desde los metadatos del CLI al `.env` raíz mediante `scripts/sync_fabric_app_config.py`. `scripts/public_config.py` permite únicamente nueve claves públicas: las cinco originales y cuatro `VITE_FABRIC_*`. Vite inyecta únicamente las seis `VITE_*` permitidas y deshabilita la carga automática de ficheros de entorno. No copies el `.env` al scaffold ni lo importes en el navegador. Ninguna variable `VITE_*` debe contener un secreto.

## Prompt de construcción

```text
Construye la demo de escenarios en el scaffold oficial de esta carpeta. Lee primero
sus instrucciones, su package.json, rayfin.yml, el esquema generado del conector
liquidityModel y los patrones reales de autenticación. No cambies de framework.

Objetivo: consultar el modelo Power BI ya conectado a Snowflake y guardar nuevas
sensibilidades en el almacenamiento de la Fabric App, sin modificar Snowflake.

Integra liquidity-feature:
1. Usa RayfinClient.create y los servicios registrados por la versión del scaffold.
   Unifica los accesos en el cliente del scaffold. No llames directamente a REST de Power BI.
2. Habilita Data por el mecanismo de la plantilla si todavía está deshabilitado.
   Registra Scenario.ts en la ruta configurada (Universal App o plantilla plana),
   y actualiza el contrato de tipos correspondiente. No crees dos servicios Data.
3. La política de backend permite create/read únicamente a claims.sub = ownerId.
   Sin acceso anónimo, actualización, borrado ni aprobación en esta demo.
4. Adapta los imports de client.example.ts al esquema y paquetes que produjo el CLI.
   Conserva el SSO oficial y toma ownerId de la sesión autenticada, no de un formulario.
5. Integra la feature en React con demo-context.json y el subject real de la sesión.
   Conserva los hooks y la caché oficial; limpia el estado al cambiar de usuario.
6. Mantén cálculo y validación de domain.mjs. Los escenarios guardan supuestos;
   los resultados se derivan del snapshot fijado. No se venden como resultados auditados.
7. Enseña la curva base y sensible por día con las primitivas de la plantilla, además
   del mínimo y días bajo objetivo. Añade una tabla si facilita el contraste.
8. Conserva estados de carga, vacío y error. Una consulta fallida nunca carga fixtures.
9. Ejecuta el build y las pruebas del scaffold y del repositorio. Revisa la pantalla
   con la validación de navegador prevista por la plantilla.

Entrega cambios locales, la lista de dependencias resueltas y los pasos de despliegue.
No declares terminada la integración si quedan imports, schema o autenticación pendientes.
```

## Publicación y ensayo

Desde la carpeta del scaffold, después de revisar la integración:

```powershell
Set-Location C:\Repos\altia-analytics-demos\apps\fabric\generated\liquidity-app
$env:npm_config_cache='C:\Repos\altia-analytics-demos\.venv\npm-cache'
# Solo si es necesario restaurar dependencias: npm ci
npm test
npm run build:fabric
npm run lint
npx rayfin up --dry-run
npx rayfin up --yes
npx rayfin up status
```

Destino actual: AppBackend `f62c9325-b43d-4e86-900d-926f4060a321` del workspace `941649cd-f9e1-42a0-ad93-a710affe5c8b`. Conserva los metadatos locales de despliegue; revisa que el plan reutiliza ese workspace antes de ejecutar. Si la sesión ha caducado, usa `npx rayfin login --tenant 6d20de0d-7ad9-4987-a70d-4f3e06b8194a`.

Si hay cambios de esquema pendientes, seguir el flujo de la versión instalada (`npx rayfin up db apply`, si corresponde). No usar `--force` para silenciar una migración destructiva.

## Recorrido de directo

1. Abrir la app y señalar la ejecución base que comparte con el informe.
2. Proponer HQLA +5 % y mantener el denominador. Mostrar curva y mínimo.
3. Escribir título y justificación, guardar el escenario y mostrar su UUID.
4. Recargar el navegador, pulsar **Sign in with Fabric** si se solicita y recuperar el mismo registro desde el backend.
5. Volver al informe: la base sigue siendo la misma. La app ha guardado una hipótesis, no recalculado Snowflake.

## Comprobaciones y límites del ensayo

Comprobados con la cuenta actual: creación, relectura, reintento con el mismo UUID, recarga, nueva entrada SSO y recuperación de supuestos y curva. Registro de prueba: `d33580b5-fa9b-4467-87f0-0e91f1af472f`. El cálculo HQLA +5 % muestra mínimo 585,0 % y cero días por debajo del objetivo ilustrativo 120 %.

La siguiente lista conserva el alcance completo de aceptación. El contraste con usuario B y los límites mediante API directa aún no se han ejecutado; los rechazos de ejecución, huella y horizonte se han ensayado offline.

- Usuario A crea un escenario y lo recupera después de cerrar/abrir la app.
- Usuario B no puede leer el UUID ni crear un registro cuyo ownerId sea A.
- El reintento con el mismo UUID no crea una segunda fila.
- Los límites numéricos se aplican también mediante una llamada API directa.
- La app rechaza un modelo con otra ejecución o filas incompletas.
- La app rechaza ratios distintos a la huella `lcrSha256` del contexto verificado, aunque el identificador de ejecución no cambie.
- El snapshot 1..30 no permite un horizonte de 150.
- Guardar no altera la base ni ejecuta notebooks de Snowflake.
- Guardar supuestos y recuperar registros está comprobado en Fabric, no en localStorage.

La feature de referencia no incorpora autorización de aprobaciones, validación de integridad referencial entre almacenes ni operaciones financieras. No atribuir esas garantías a la demo.
