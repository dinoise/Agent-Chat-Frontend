# State Delta - ¿Es Necesario?

## Respuesta Corta

**NO es estrictamente necesario** para mantener el contexto de la conversación. El contexto se mantiene automáticamente gracias a:

1. **VertexAiSessionService**: Persiste automáticamente los mensajes y respuestas
2. **session_id**: Vincula todos los mensajes de una conversación
3. **Agent Engine**: Gestiona el historial automáticamente

## Cuándo SÍ usar State Delta

Use `state_delta` cuando necesite almacenar **metadata adicional** que NO es parte de la conversación normal:

### Ejemplos de Uso Válido

1. **Preferencias de usuario**:
```python
state_delta = {
    'user_language': 'es',
    'user_timezone': 'America/Mexico_City'
}
```

2. **Tracking de métricas**:
```python
state_delta = {
    'total_messages': 15,
    'session_duration': 300,  # segundos
    'tools_used': ['calculator', 'search']
}
```

3. **Información de negocio**:
```python
state_delta = {
    'loan_application_id': '12345',
    'application_status': 'in_review',
    'risk_score': 0.75
}
```

## Cuándo NO usar State Delta

❌ **NO usar para**:
- Mantener historial de conversación (ya se hace automáticamente)
- Guardar el último mensaje (innecesario)
- Timestamp de mensajes (Agent Engine ya lo hace)

## Cómo Implementar State Delta (Si es necesario)

### Paso 1: Importar dependencias

```python
from google.adk.events import Event, EventActions
```

### Paso 2: Crear método helper

```python
async def _update_session_state(
    self,
    remote_session: Any,
    state_delta: Dict[str, Any]
) -> None:
    """Actualiza el estado de la sesión con información adicional"""
    try:
        # Crear evento con actions
        actions_with_update = EventActions(state_delta=state_delta)

        system_event = Event(
            invocation_id=str(uuid.uuid4()),
            author="system",
            actions=actions_with_update,
            timestamp=time.time()
        )

        # Append event usando session_service
        await self.session_manager.session_service.append_event(
            remote_session,
            system_event
        )

        logger.info(f"Estado actualizado: {list(state_delta.keys())}")

    except Exception as e:
        logger.error(f"Error actualizando estado: {e}")
        # No fallar la conversación por esto
```

### Paso 3: Llamar después del stream

```python
# En process_message_stream(), DESPUÉS del for loop

for event in self.remote_app.stream_query(...):
    processed_event = self._process_single_event(event)
    if processed_event:
        yield processed_event

# DESPUÉS del stream, si necesitas guardar metadata
if state_delta:
    await self._update_session_state(remote_session, state_delta)
```

## Ejemplo Completo (Opcional)

```python
async def process_message_stream(
    self,
    session_id: str,
    user_input: str,
    images: Optional[List[Dict[str, Any]]] = None
) -> AsyncGenerator[dict[str, str], None]:
    # ... código existente ...

    remote_session = await self.get_user_session(session_id)
    session_vertex_id = remote_session.id if hasattr(remote_session, 'id') else None

    # Streamear eventos
    for event in self.remote_app.stream_query(
        user_id=session_id,
        session_id=session_vertex_id,
        message=content_message
    ):
        processed_event = self._process_single_event(event)
        if processed_event:
            yield processed_event

    # OPCIONAL: Solo si necesitas metadata adicional
    # state_delta = {
    #     'conversation_language': 'es',
    #     'total_interactions': get_total_interactions(session_id)
    # }
    # await self._update_session_state(remote_session, state_delta)
```

## Recomendación Final

Para tu caso de uso actual (chat con agente), **NO necesitas state_delta**. El contexto se mantiene automáticamente.

Solo implementa state_delta si en el futuro necesitas:
- Almacenar información de negocio (IDs de aplicaciones, estados, etc.)
- Tracking de métricas personalizadas
- Preferencias de usuario persistentes

## Verificación

Para confirmar que el contexto se mantiene sin state_delta:

```bash
# Primera llamada
curl -X POST http://localhost:8080/api/llm/call \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Mi nombre es Juan y tengo 30 años",
    "session_id": "test-001"
  }'

# Segunda llamada - debe recordar
curl -X POST http://localhost:8080/api/llm/call \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "¿Cuál es mi nombre y edad?",
    "session_id": "test-001"
  }'

# Esperado: "Tu nombre es Juan y tienes 30 años"
```

Si funciona → NO necesitas state_delta
Si NO funciona → Hay otro problema de configuración
