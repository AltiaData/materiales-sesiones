# Materiales de sesiones

Este repositorio reúne los materiales de tres sesiones de ALTIA. Cada carpeta contiene los recursos y la documentación técnica de su demostración.

## Más allá de tus datos: IA gobernada, valor real

Sesión de **Databricks** para el evento [Business Meeting | Más allá de tus datos: IA gobernada, valor real](https://www.altiacompany.com/es/insights/eventos-webinars/ia-gobernada-valor-real). La demostración de Unity Gateway para Mallorca Business Meeting combina un flujo de **Revenue en Databricks Apps** y otro de **Atención al huésped en Microsoft Foundry**, conectado mediante MCP. Incluye un portal ALTIA y utiliza datos sintéticos.

Materiales: [`databricks-unity-gateway-demo/`](databricks-unity-gateway-demo/).

## Beyond Banking: From AI to Value

Sesión de **analítica corporativa** para el evento [Business Meeting | Beyond Banking: From AI to Value](https://www.altiacompany.com/es/insights/eventos-webinars/beyond-banking-ai-value). Los materiales preparan tres recorridos: crear un informe de Power BI conectado a Snowflake, crear una Fabric App y definir una Semantic View en Fabric. Incluyen réplicas del conjunto de datos en Fabric y Databricks para las demostraciones.

Materiales: [`altia-analytics-demos/`](altia-analytics-demos/).

## ¿Cómo evaluar proyectos de IA Generativa en el mundo empresarial?

Sesión de **evaluación de IA Generativa y RAG** en la Facultad de Informática de la Universidad de A Coruña (Grado en Inteligencia Artificial). La demostración evalúa un mini-RAG de RR. HH. sobre una normativa ficticia con **DeepEval** (open source, Python): calidad, grounding, seguridad, robustez y latencia. El modelo evaluado y el juez (LLM-as-a-judge) se ejecutan en local con **Foundry Local** (Microsoft Foundry on Windows).

Materiales: [`udc-evaluacion-genai-demo/`](udc-evaluacion-genai-demo/).

## Un único repositorio para todas las sesiones

Las demos son carpetas de este repositorio, sin submódulos ni repositorios Git anidados. Comparten el historial y el remoto `https://github.com/AltiaData/materiales-sesiones.git`; cada demo conserva sus dependencias, configuración e instrucciones específicas.

```text
materiales-sesiones/
├── .github/workflows/          # Pruebas offline de las demos
├── altia-analytics-demos/      # Snowflake, Power BI y Fabric
├── databricks-unity-gateway-demo/  # Unity Gateway, agentes y portal
├── udc-evaluacion-genai-demo/  # Evaluación de RAG con DeepEval y Foundry Local
├── .gitignore
├── LICENSE
└── README.md
```

```powershell
git clone https://github.com/AltiaData/materiales-sesiones.git
Set-Location materiales-sesiones
git pull --ff-only

# Entrar en la demo antes de seguir su README.
Set-Location altia-analytics-demos
```

Ejecuta las operaciones Git sobre este repositorio y los comandos de instalación, pruebas o ejecución desde la carpeta de la demo correspondiente. No hace falta ejecutar `git init` ni `git submodule` dentro de las demos.

Los archivos `.env`, credenciales, entornos virtuales, dependencias instaladas y resultados locales permanecen excluidos de Git. Las plantillas `.env.example` sí se versionan. La integración conserva los cambios locales existentes y el README publicado; los historiales Git anteriores de las demos se han respaldado fuera del repositorio.

Para comprobar analítica sin conectar con servicios cloud, desde la raíz:

```powershell
.\altia-analytics-demos\scripts\Test-Repository.ps1
```

El workflow [analytics-tests.yml](.github/workflows/analytics-tests.yml) ejecuta las pruebas offline desde `altia-analytics-demos/`. Las validaciones y operaciones de Databricks se describen en su [README](databricks-unity-gateway-demo/README.md); no se despliegan recursos al sincronizar este repositorio.

El workflow [gateway-load-tests.yml](.github/workflows/gateway-load-tests.yml) comprueba los controles de coste del [generador de carga de Unity Gateway](databricks-unity-gateway-demo/docs/Carga_controlada_Unity_Gateway.md) sin credenciales ni inferencias.

La [demo de Smart Routing con Codex](databricks-unity-gateway-demo/docs/Smart_Routing_Codex.md) prepara ejercicios comparables para Codex + Omnigent, con comprobaciones locales y una plantilla de evidencias de consumo.
