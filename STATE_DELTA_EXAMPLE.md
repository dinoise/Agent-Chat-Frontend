# Ejemplo Completo de State Delta

## Implementación Realizada

Se ha implementado `state_delta` como ejemplo de aprendizaje en el código.

### 1. Imports Agregados

```python
# En llm_orchestrator.py línea 10
from google.adk.events import Event, EventActions
```

### 2. Método Helper Creado

```python
async def _update_session_state(
    self,
    remote_session: Any,
    state_delta: Dict[str, Any]
) -> None:
    """
    Actualiza el estado de la sesión con metadata adicional.

    Args:
        remote_session: Objeto Session de Vertex AI
        state_delta: Diccionario con cambios de estado
    """
    try:
        # 1. Crear EventActions con el state_delta
        actions_with_update = EventActions(state_delta=state_delta)

        # 2. Crear un Event del sistema
        system_event = Event(
            invocation_id=str(uuid.uuid4()),
            author="system",
            actions=actions_with_update,
            timestamp=time.time()
        )

        # 3. Append el evento a la sesión
        await self.session_manager.session_service.append_event(
            remote_session,
            system_event
        )

        logger.info(f"Estado actualizado: {list(state_delta.keys())}")

    except Exception as e:
        logger.error(f"Error actualizando estado: {e}")
```

### 3. Uso en process_message_stream

```python
# Después del streaming (líneas 452-469)

# Definir metadata a guardar
state_delta = {
    'user_language': 'es',
    'user_timezone': 'America/Mexico_City',
    'last_interaction_time': time.time(),
    'message_count': 1
}

# Actualizar el estado
await self._update_session_state(remote_session, state_delta)
```

## Cómo Funciona

### Flujo Completo

```
1. Usuario envía mensaje
   ↓
2. Stream de respuesta del agente
   ↓
3. Generador yielda eventos al cliente
   ↓
4. Después del stream COMPLETO
   ↓
5. Se crea Event con state_delta
   ↓
6. Se hace append_event a la sesión
   ↓
7. State se persiste en Vertex AI
```

### Estructura del Event

```python
Event(
    invocation_id="uuid-123",      # ID único del evento
    author="system",                # Quien genera el evento
    actions=EventActions(           # Acciones del evento
        state_delta={               # Cambios de estado
            'user_language': 'es',
            'user_timezone': 'America/Mexico_City'
        }
    ),
    timestamp=1234567890.123        # Cuándo ocurrió
)
```

## Verificar State Delta

### Método 1: Logs

Después de enviar un mensaje, deberías ver en los logs:

```
INFO - Estado de sesión actualizado con keys: ['user_language', 'user_timezone', 'last_interaction_time', 'message_count']
```

### Método 2: Inspeccionar Session Object

Puedes recuperar y ver el estado:

```python
# En session_manager.py o llm_orchestrator.py
session = await session_service.get_session(
    app_name=app_name,
    user_id=user_id,
    session_id=session_id
)

print(f"Estado de la sesión: {session.state}")
# Output:
# {
#   'conversation_metadata': {...},
#   'user_language': 'es',
#   'user_timezone': 'America/Mexico_City',
#   'last_interaction_time': 1234567890.123,
#   'message_count': 1
# }
```

### Método 3: Agregar Endpoint de Debug

Puedes agregar un endpoint para ver el estado:

```python
# En llm_routes.py
@bp.route('/session/state/<session_id>', methods=['GET'])
async def get_session_state(session_id):
    """Obtiene el estado actual de una sesión (debug)"""
    orchestrator: LLMOrchestrator = current_app.orchestrator

    # Obtener sesión
    remote_session = await orchestrator.get_user_session(session_id)

    if not remote_session:
        return jsonify({"error": "Session not found"}), 404

    # Retornar el estado
    return jsonify({
        "session_id": remote_session.id if hasattr(remote_session, 'id') else None,
        "state": remote_session.state if hasattr(remote_session, 'state') else {},
        "last_update": remote_session.last_update_time if hasattr(remote_session, 'last_update_time') else None
    }), 200
```

Luego puedes consultar:

```bash
curl http://localhost:8080/api/llm/session/state/test-session-001
```

Response:
```json
{
  "session_id": "3267158669761970176",
  "state": {
    "conversation_metadata": {
      "user_id": "test-session-001",
      "session_type": "chat",
      "created_at": 1234567890.123
    },
    "user_language": "es",
    "user_timezone": "America/Mexico_City",
    "last_interaction_time": 1234567890.456,
    "message_count": 1
  },
  "last_update": 1234567890.789
}
```

## Casos de Uso Reales

### 1. Preferencias de Usuario

```python
state_delta = {
    'user_language': detected_language,  # 'es', 'en', 'fr'
    'user_timezone': user_timezone,      # 'America/Mexico_City'
    'notification_enabled': True,
    'theme': 'dark'
}
```

### 2. Tracking de Conversación

```python
# Incrementar contador en cada mensaje
current_state = remote_session.state
message_count = current_state.get('message_count', 0) + 1

state_delta = {
    'message_count': message_count,
    'avg_response_time': calculate_avg_response_time(),
    'tools_used': list(set(current_state.get('tools_used', []) + [tool_name]))
}
```

### 3. Información de Negocio (Loan Application)

```python
state_delta = {
    'loan_application_id': '12345-ABC',
    'application_status': 'in_review',
    'risk_score': 0.75,
    'credit_score': 680,
    'approved_amount': 50000
}
```

### 4. A/B Testing

```python
state_delta = {
    'experiment_id': 'exp-123',
    'variant': 'B',
    'feature_flags': {
        'new_ui': True,
        'advanced_tools': False
    }
}
```

## Ejemplo Completo de Test

```bash
# 1. Enviar primer mensaje
curl -X POST http://localhost:8080/api/llm/call?session_id=demo-001 \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hola, soy María"}'

# 2. Ver estado guardado (si implementas el endpoint)
curl http://localhost:8080/api/llm/session/state/demo-001

# Expected output:
# {
#   "state": {
#     "user_language": "es",
#     "user_timezone": "America/Mexico_City",
#     "message_count": 1,
#     ...
#   }
# }

# 3. Enviar segundo mensaje
curl -X POST http://localhost:8080/api/llm/call?session_id=demo-001 \
  -H "Content-Type: application/json" \
  -d '{"prompt": "¿Cuál es mi nombre?"}'

# 4. Ver estado actualizado
curl http://localhost:8080/api/llm/session/state/demo-001

# Expected: message_count debería ser 2
```

## Desactivar State Delta

Si NO necesitas metadata adicional, simplemente comenta las líneas 452-469 en `llm_orchestrator.py`:

```python
# ========== EJEMPLO DE STATE DELTA (OPCIONAL) ==========
# state_delta = {
#     'user_language': 'es',
#     'user_timezone': 'America/Mexico_City',
#     ...
# }
# await self._update_session_state(remote_session, state_delta)
# ========================================================
```

El contexto de conversación seguirá funcionando perfectamente sin esto.

## Conclusión

- ✅ **Implementación completa de state_delta** en el código
- ✅ **Método helper `_update_session_state()`** creado
- ✅ **Ejemplo funcional** en `process_message_stream()`
- 📝 **Opcional**: Puedes comentar o remover si no lo necesitas
- 🎯 **Propósito**: Solo para metadata adicional, NO para contexto de conversación
