# Trabajo en este repositorio

Lee README.md y contracts/liquidity-demo.json antes de desarrollar. El repositorio prepara demostraciones; no está conectado por defecto a cuentas productivas.

- El origen existente es de solo lectura. No ejecutar scripts setup/teardown ni notebooks de C:\Repos\sfguide-liquidity-risk-agent.
- La base común se fija por timestamp NTZ(9), grano y run_id. Nunca usar MAX(timestamp) dinámico después de exportar.
- Usar las skills oficiales de Microsoft para crear el modelo y el informe Power BI; no presentar estos prompts como skills oficiales ni copiar sus nombres a instrucciones propias.
- Reutilizar el scaffold oficial Fabric Apps, sus instrucciones y su SSO. Consultar la documentación correspondiente a la versión generada.
- Los módulos de apps/fabric/feature son código de la solución de referencia, no un SDK ni una app cloud desplegada.
- No leer ni imprimir secretos de .env, perfiles o claves. No poner credenciales Snowflake en PBIP ni VITE_*.
- Usar Decimal o aritmética fija para comparar datos. No sumar ratios ni stocks entre días.
- Los escenarios nuevos son sensibilidades uniformes; no representan escenarios del notebook original ni cumplimiento regulatorio.
- No añadir datos ficticios como fallback de una conexión que falla.
- Antes de una escritura, mostrar el destino y ejecutar el modo plan cuando exista. El alcance de una demo no autoriza borrar tablas originales.
- Validar con scripts/Test-Repository.ps1 y separar pruebas locales de verificaciones autenticadas.
- No atribuir revisiones, despliegues, permisos o resultados que no se hayan observado.
