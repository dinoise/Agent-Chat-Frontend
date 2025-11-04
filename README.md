# MaxiKash Agent Frontend

API Flask para orquestación de agentes de IA conversacionales usando Google Cloud Vertex AI y Gemini. El proyecto gestiona sesiones de usuarios, streaming de respuestas en tiempo real y soporte multimodal (texto e imágenes).

---

## Contenido

1. [Características](#características)
2. [Requisitos Previos](#requisitos-previos)
3. [Instalación](#instalación)
4. [Estructura del Proyecto](#estructura-del-proyecto)
5. [Configuración](#configuración)
6. [Ejecución](#ejecución)
7. [API Endpoints](#api-endpoints)
8. [Logging](#logging)
9. [Deployment](#deployment)

---

## Características

- Orquestación de agentes de IA con Google Cloud Vertex AI Agent Engines
- Integración con Gemini 2.0 Flash para procesamiento de lenguaje natural
- Gestión de sesiones persistentes en Vertex AI Session Service
- Streaming de respuestas en tiempo real con Server-Sent Events (SSE)
- Soporte multimodal: procesamiento de texto e imágenes
- **🛡️ Google Cloud Model Armor**: Protección contra prompt injection, jailbreak, y contenido malicioso
- **Sistema de logging centralizado con soporte para Cloud Logging**
- **Configuración con Pydantic Settings para validación automática**
- **Frontend modular con ES6 modules** para mejor mantenibilidad
- Interfaz web incluida para pruebas
- Deployment optimizado con Docker y Gunicorn
- Logs estructurados con niveles configurables (DEBUG, INFO, WARNING, ERROR)

---

## Requisitos Previos

Antes de comenzar, asegúrate de tener instalado:

- **Python 3.13** (especificado en `.python-version`)
- **Pip** (administrador de paquetes de Python)
- **Git**
- **Google Cloud CLI** (`gcloud`) - para autenticación y deployment
- Cuenta de Google Cloud con permisos en Vertex AI

---

## Instalación

### 1. Clonar el repositorio

```bash
git clone <repository-url>
cd mk-srv-agent-frontend
```

### 2. Crear y activar entorno virtual

```bash
python3 -m venv venv
```

Activar el entorno:

- **Linux/Mac**:
  ```bash
  source venv/bin/activate
  ```

- **Windows**:
  ```bash
  .\venv\Scripts\activate
  ```

### 3. Instalar dependencias Python

```bash
pip install -r requirements.txt
```

**Nota**: Si tienes problemas con `google-cloud-aiplatform`, instálala primero:

```bash
pip install "google-cloud-aiplatform[agent_engines,adk]==1.118.0"
pip install -r requirements.txt
```

### 4. Instalar dependencias Node.js (para Tailwind CSS)

```bash
npm install
```

### 5. Compilar CSS de Tailwind

```bash
# Build único (para producción)
npm run build:css

# O modo watch (para desarrollo)
npm run watch:css
```

---

## Estructura del Proyecto

```
mk-srv-agent-frontend/
├── app/
│   ├── __init__.py              # Inicialización de la app Flask
│   ├── main.py                  # Entry point de la aplicación
│   ├── core/                    # Módulo central
│   │   ├── __init__.py          # Exporta settings y get_logger
│   │   ├── config.py            # Configuración con Pydantic Settings
│   │   └── logging.py           # Sistema de logging centralizado
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── llm_routes.py        # Endpoints de la API para LLM
│   │   └── web_routes.py        # Rutas para interfaz web
│   ├── llm_orchestrator/
│   │   ├── __init__.py
│   │   ├── llm_orchestrator.py  # Orquestador principal de LLM
│   │   └── session_manager.py   # Gestión de sesiones Vertex AI
│   ├── security/                # 🛡️ Módulo de seguridad (Model Armor)
│   │   ├── __init__.py
│   │   ├── model_armor_handler.py  # Handler de Model Armor
│   │   └── security_responses.py   # Respuestas estructuradas de seguridad
│   ├── utils/
│   │   ├── __init__.py
│   │   └── utils.py             # Utilidades (Secret Manager, BigQuery, etc.)
│   ├── static/                  # Archivos estáticos
│   │   ├── css/
│   │   │   ├── input.css        # CSS fuente de Tailwind (editar este)
│   │   │   └── output.css       # CSS compilado (generado automáticamente)
│   │   ├── js/
│   │   │   ├── index.js         # JavaScript frontend (orchestrator)
│   │   │   └── modules/         # 📦 Módulos ES6
│   │   │       ├── utils.js     # Utilidades
│   │   │       ├── ui.js        # Controles de UI
│   │   │       ├── session.js   # Manejo de sesión
│   │   │       ├── images.js    # Manejo de imágenes
│   │   │       ├── messages.js  # Renderizado de mensajes
│   │   │       ├── security.js  # Notificaciones de seguridad
│   │   │       ├── history.js   # Carga de historial
│   │   │       └── streaming.js # SSE streaming
│   │   └── imgs/                # Imágenes estáticas
│   └── templates/               # Templates HTML (con Tailwind)
├── requirements.txt             # Dependencias de Python
├── package.json                 # Dependencias de Node.js (Tailwind CSS)
├── package-lock.json            # Lock file de npm
├── tailwind.config.js           # Configuración de Tailwind CSS
├── Dockerfile                   # Configuración Docker (incluye Node.js)
├── gunicorn.conf.py            # Configuración de Gunicorn
├── .env                        # Variables de entorno (no commiteado)
├── .dockerignore
├── .gitignore
└── README.md
```

### Cambios Recientes en la Estructura

- **`config/` → `core/`**: Carpeta renombrada para mejor organización
- **Pydantic Settings**: Configuración con validación automática de tipos
- **Sistema de Logging Centralizado**: Logger con colores en local y Cloud Logging en producción
- **🛡️ `security/`**: Nuevo módulo para Model Armor (validación de inputs/outputs)
- **📦 `static/js/modules/`**: Frontend modularizado en 8 módulos ES6 especializados

---

## Configuración

### Variables de Entorno

Crea un archivo `.env` en la raíz del proyecto con las siguientes variables:

```bash
# Entorno Flask
FLASK_ENV="dev"                    # dev o prod

# Nivel de Logging (opcional)
LOG_LEVEL="INFO"                   # DEBUG, INFO, WARNING, ERROR, CRITICAL

# Google Cloud
GOOGLE_CLOUD_PROJECT="tu-proyecto-gcp"
GOOGLE_CLOUD_LOCATION="us-central1"

# Vertex AI Agent Engine
AGENT_ENGINE_ID="tu-agent-engine-id"

# 🛡️ Model Armor (Seguridad)
MODEL_ARMOR_ENABLED="True"         # Habilitar/deshabilitar Model Armor
MODEL_ARMOR_TEMPLATE_ID="tu-template-id"  # ID del template de Model Armor
MODEL_ARMOR_FAIL_CLOSED="True"     # Si falla Model Armor, bloquear (True) o permitir (False)

# Seguridad
SECRET_KEY="tu-secret-key-para-sesiones"
```

### Pydantic Settings

El proyecto usa **Pydantic Settings** para:
- ✅ Validación automática de tipos
- ✅ Valores por defecto
- ✅ Computed fields (`IS_LOCAL`, `IS_NOT_LOCAL`)
- ✅ Documentación inline

Ejemplo de uso en código:
```python
from core import settings

# Acceder a configuración
project_id = settings.GOOGLE_CLOUD_PROJECT
is_local = settings.IS_LOCAL
```

### Autenticación con Google Cloud

Para ejecutar localmente, autentícate con Google Cloud:

```bash
gcloud auth application-default login
```

Esto abrirá tu navegador para iniciar sesión con una cuenta que tenga permisos en el proyecto de GCP.

---

## Ejecución

### Desarrollo Local

**Opción 1 - Build manual (simple):**
```bash
# 1. Compila CSS una vez
npm run build:css

# 2. Ejecuta Flask
python app/main.py
```

**Opción 2 - Watch automático (recomendado):**

Abre 2 terminales:

**Terminal 1 - Tailwind en modo watch:**
```bash
npm run watch:css
```

**Terminal 2 - Flask:**
```bash
python app/main.py
```

La aplicación estará disponible en `http://0.0.0.0:8080`

**Logs en desarrollo**:
- Colores en la terminal (ColoredFormatter)
- Nivel DEBUG activo por defecto
- Fácil seguimiento del flujo de ejecución
- Tailwind recompila automáticamente al detectar cambios en HTML/JS

### Producción (con Gunicorn)

```bash
gunicorn --bind 0.0.0.0:8080 --timeout 300 --workers 2 app.main:app
```

**Logs en producción**:
- Integración automática con Google Cloud Logging
- Nivel INFO por defecto
- Logs centralizados en Cloud Logging Explorer

---

## 🛡️ Model Armor - Protección de Seguridad

### ¿Qué es Model Armor?

Google Cloud Model Armor protege tu aplicación contra:
- **Prompt Injection**: Intentos de manipular el comportamiento del LLM
- **Jailbreak**: Eludir políticas de seguridad
- **Contenido Malicioso**: SQL injection, command injection, etc.
- **Data Leakage**: Exposición de información sensible en respuestas
- **Imágenes Inapropiadas**: Contenido visual no seguro

### Validación en 2 Niveles

1. **Input Validation** (antes de enviar al LLM):
   - Valida prompts de texto
   - Valida imágenes subidas
   - Bloquea contenido malicioso antes de procesar

2. **Output Validation** (respuestas del LLM):
   - Valida cada chunk de respuesta durante streaming
   - Detecta y bloquea data leakage
   - Sanitiza contenido sensible automáticamente

### Configuración

```bash
# .env
MODEL_ARMOR_ENABLED="True"
MODEL_ARMOR_TEMPLATE_ID="tu-template-id"
MODEL_ARMOR_FAIL_CLOSED="True"  # Bloquear si falla (recomendado para producción)
```

### Códigos de Error

| Código | Descripción |
|--------|-------------|
| MA_001 | Prompt injection detectado |
| MA_002 | Intento de jailbreak |
| MA_003 | SQL injection |
| MA_006 | Contenido dañino |
| MA_008 | Imagen inapropiada |
| MA_RESPONSE_BLOCKED | Respuesta del LLM bloqueada |

Para más detalles, ver:
- `RESPONSE_VALIDATION_README.md` - Validación de respuestas
- `SECURITY_RESPONSES_README.md` - Respuestas estructuradas

---

## 📦 Frontend Modular

### Arquitectura ES6 Modules

El frontend está modularizado en **8 módulos especializados** para mejor mantenibilidad:

```
static/js/
├── index.js (238 líneas)        # Orchestrator principal
└── modules/
    ├── utils.js (45 líneas)      # Utilidades (escapeHtml, base64, scroll)
    ├── ui.js (133 líneas)        # Controles de UI, dark mode, loading
    ├── session.js (91 líneas)    # Manejo de user_id y session_id
    ├── images.js (120 líneas)    # Selección y preview de imágenes
    ├── messages.js (232 líneas)  # Renderizado de mensajes y markdown
    ├── security.js (172 líneas)  # Notificaciones de seguridad
    ├── history.js (216 líneas)   # Carga de historial con paginación
    └── streaming.js (300 líneas) # SSE streaming y reset
```

### Ventajas de la Modularización

- ✅ **Mantenibilidad**: Cada módulo tiene una responsabilidad única
- ✅ **Testing**: Módulos testeables de forma independiente
- ✅ **Reutilización**: Funciones importables donde se necesiten
- ✅ **Colaboración**: Múltiples desarrolladores sin conflictos
- ✅ **Escalabilidad**: Fácil agregar nuevas funcionalidades

### Ejemplo de Uso

```javascript
// Importar módulos necesarios
import { showLoading, disableInputControls } from './modules/ui.js';
import { addMessageToUI } from './modules/messages.js';
import { askQuestionStream } from './modules/streaming.js';

// Usar funciones
disableInputControls(sendButton, imageButton);
showLoading(true, loadingIndicator, chatMain);

await askQuestionStream(prompt, images, onChunk, onComplete, onError);
```

---

## API Endpoints

### POST `/api/llm/call`

Envía un mensaje al agente y recibe respuesta en streaming.

**Body**:
```json
{
  "prompt": "Hola, ¿cómo estás?",
  "user_id": "uuid-del-usuario",
  "session_id": "id-sesion-opcional",
  "images": [
    {
      "data": "base64-encoded-image",
      "mime_type": "image/jpeg",
      "display_name": "nombre_imagen"
    }
  ]
}
```

**Response**: Stream de Server-Sent Events (SSE)

```
data: {"type": "text_chunk", "content": "Hola", "metadata": {...}}
data: {"type": "text_chunk", "content": " ¿cómo", "metadata": {...}}
...
data: {"type": "end"}
```

### POST `/api/llm/reset`

Reinicia una conversación creando una nueva sesión.

**Body**:
```json
{
  "user_id": "uuid-del-usuario",
  "session_id": "id-sesion-actual"
}
```

**Response**:
```json
{
  "status": "conversation reset",
  "user_id": "uuid-del-usuario",
  "old_session_id": "sesion-anterior",
  "new_session_id": "nueva-sesion"
}
```

### GET `/api/llm/session/stats`

Obtiene estadísticas del gestor de sesiones.

**Response**:
```json
{
  "session_manager": {
    "type": "VertexAiSessionService",
    "stateless": true,
    "note": "Sin cache local - todas las sesiones en Vertex AI"
  },
  "vertex_ai": {
    "available": true
  }
}
```

### GET `/api/llm/session/state/<user_id>/<session_id>`

Obtiene el estado completo de una sesión (debug).

---

## Logging

### Sistema de Logging Centralizado

El proyecto usa un sistema de logging especializado con las siguientes características:

#### En Desarrollo (Local)
```python
from core import get_logger

logger = get_logger(__name__)
logger.debug("Mensaje de debug")    # Cyan
logger.info("Información importante") # Verde
logger.warning("Advertencia")        # Amarillo
logger.error("Error crítico")        # Rojo
```

**Características**:
- ✅ Colores ANSI para mejor legibilidad
- ✅ Nivel DEBUG activado por defecto
- ✅ Formato: `timestamp - level - module - message`

#### En Producción (Cloud Run)
```python
# El mismo código, automáticamente se integra con Cloud Logging
logger.info("Usuario conectado")
logger.error("Error en proceso", exc_info=True)
```

**Características**:
- ✅ Logs enviados automáticamente a Cloud Logging
- ✅ Nivel INFO por defecto
- ✅ Búsqueda y filtrado en Cloud Console
- ✅ Stack traces completos con `exc_info=True`

#### Niveles de Logging

| Nivel | Uso | Ejemplo |
|-------|-----|---------|
| **DEBUG** | Detalles de flujo de ejecución | `logger.debug(f"Evento: {event}")` |
| **INFO** | Eventos importantes | `logger.info("Sesión creada")` |
| **WARNING** | Situaciones anormales | `logger.warning("Sesión no encontrada")` |
| **ERROR** | Errores que requieren atención | `logger.error(f"Error: {e}", exc_info=True)` |
| **CRITICAL** | Fallos críticos del sistema | `logger.critical("Sistema caído")` |

#### Configurar Nivel de Logging

En `.env`:
```bash
# Desarrollo - ver todo
LOG_LEVEL=DEBUG

# Staging - eventos importantes
LOG_LEVEL=INFO

# Producción - solo warnings y errores
LOG_LEVEL=WARNING
```

#### Loggers Suprimidos Automáticamente

Para reducir ruido, estos loggers se configuran automáticamente en WARNING:
- `urllib3`
- `google.auth`
- `google.api_core`
- `google.genai.types`
- `werkzeug`

---

## Deployment

### Docker

El proyecto incluye un `Dockerfile` optimizado para Python 3.13 y Node.js 20.

**Qué hace el Dockerfile automáticamente:**
1. ✅ Instala Node.js 20 LTS
2. ✅ Instala dependencias de Python
3. ✅ Instala dependencias de npm (Tailwind CSS)
4. ✅ **Compila Tailwind CSS** (genera `output.css` minificado)
5. ✅ Configura y ejecuta Gunicorn

**Build**:
```bash
docker build -t mk-srv-agent-frontend .
```

**Run**:
```bash
docker run -p 8080:8080 \
  -e GOOGLE_CLOUD_PROJECT="tu-proyecto" \
  -e AGENT_ENGINE_ID="tu-agent-id" \
  -e SECRET_KEY="tu-secret-key" \
  -e LOG_LEVEL="INFO" \
  mk-srv-agent-frontend
```

**Nota**: El CSS compilado (`output.css`) se genera automáticamente durante el build de Docker.

### Google Cloud Run

El proyecto está configurado para deployment en Cloud Run.

```bash
# Configurar proyecto
gcloud config set project TU_PROYECTO

# Build y deploy
gcloud run deploy mk-srv-agent-frontend \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars FLASK_ENV=prod,LOG_LEVEL=INFO
```

---

## Tecnologías Utilizadas

- **Backend**: Flask 3.1+, Python 3.13
- **Frontend**: Tailwind CSS 3.4+, Vanilla JavaScript
- **Configuración**: Pydantic 2.10, Pydantic-Settings 2.7
- **IA/ML**: Google Cloud Vertex AI, Gemini 2.0 Flash
- **Deployment**: Docker, Gunicorn, Google Cloud Run, Node.js 20
- **Gestión de Sesiones**: Vertex AI Session Service
- **Seguridad**: Cryptography, Google Secret Manager
- **Base de datos**: PostgreSQL (Flask-SQLAlchemy)
- **Logging**: Google Cloud Logging (producción), ColoredFormatter (desarrollo)

---

## Mejoras Recientes

### v2.2 - Seguridad y Modularización (2025)

- ✅ **🛡️ Google Cloud Model Armor**:
  - Validación de inputs (prompts, imágenes)
  - Validación de outputs (respuestas del LLM)
  - 10 códigos de error específicos (MA_001 - MA_009)
  - Respuestas estructuradas user-friendly
  - Notificaciones visuales en frontend
- ✅ **📦 Frontend Modularizado**:
  - De 1 archivo (1,230 líneas) → 9 archivos modulares
  - 8 módulos ES6 especializados
  - Mejor mantenibilidad y testing
  - Arquitectura escalable
- ✅ **Mejoras de UX en Seguridad**:
  - Notificaciones animadas con sugerencias
  - Re-habilitación de controles para reintentar
  - Analytics tracking de violaciones
  - Auto-dismiss después de 10 segundos

### v2.1 - Migración a Tailwind CSS (2025)

- ✅ **Migración completa a Tailwind CSS 3.4**:
  - Eliminación de 680 líneas de CSS personalizado
  - Sistema de diseño consistente con utility classes
  - Dark mode nativo con clase `dark:`
  - Colores de marca personalizados preservados
- ✅ **Build optimizado**:
  - Dockerfile con Node.js 20 LTS
  - Compilación automática de CSS en producción
  - Watch mode para desarrollo
- ✅ **Mejoras de UX**:
  - Animaciones suaves (fade-in, typing indicator)
  - Transiciones fluidas en hover/focus
  - Mejor responsive design
  - Feedback visual mejorado

### v2.0 - Refactorización Core (2025)

- ✅ **Migración a Pydantic Settings**: Validación automática de configuración
- ✅ **Sistema de Logging Centralizado**:
  - Colores en desarrollo
  - Cloud Logging en producción
  - Niveles configurables por ambiente
- ✅ **Estructura Modular**:
  - `config/` → `core/`
  - Mejor separación de responsabilidades
- ✅ **Eliminación de `print()` statements**: Reemplazados por logger estructurado
- ✅ **Computed Fields**: Lógica derivada (`IS_LOCAL`, `IS_NOT_LOCAL`)

---

## Notas Adicionales

- Las sesiones se gestionan completamente en Vertex AI - no hay cache local
- El proyecto soporta procesamiento asíncrono con asyncio para mejor rendimiento
- Los logs se almacenan automáticamente en Cloud Logging cuando se ejecuta en Cloud Run
- La aplicación usa ProxyFix para funcionar correctamente detrás de proxies (Cloud Run)
- El sistema de logging detecta automáticamente el ambiente (local vs cloud)
- **Tailwind CSS**: El archivo `output.css` se genera automáticamente - no editarlo manualmente
- **Documentación de Tailwind**: Ver `TAILWIND_README.md` para guía completa de desarrollo con Tailwind

---

## Troubleshooting

### Problema: Logs no aparecen en Cloud Logging

**Solución**: Verifica que `GOOGLE_CLOUD_PROJECT` esté configurado correctamente y que la cuenta de servicio tenga permisos de Logging.

### Problema: Nivel de logging incorrecto

**Solución**: Configura `LOG_LEVEL` en `.env`:
```bash
LOG_LEVEL=DEBUG  # Para desarrollo
LOG_LEVEL=INFO   # Para producción
```

### Problema: Colores no se muestran en terminal

**Solución**: Los colores solo funcionan en local. En Cloud Run se usa formato estándar.

### Problema: Los estilos no se aplican o se ven mal

**Solución**: Asegúrate de haber compilado Tailwind CSS:
```bash
npm run build:css
```

Para desarrollo continuo, usa:
```bash
npm run watch:css
```

### Problema: Docker build falla al compilar Tailwind

**Solución**: Verifica que `package.json` y `package-lock.json` estén commiteados en el repositorio. El Dockerfile necesita estos archivos para instalar Tailwind.

### Problema: Cambios en HTML no se reflejan en los estilos

**Solución**: Si estás usando `watch:css`, Tailwind debería recompilar automáticamente. Si no, ejecuta manualmente:
```bash
npm run build:css
```
