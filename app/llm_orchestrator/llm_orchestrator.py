import uuid
import time
import base64
import logging
import vertexai

from typing import Any, Dict, Optional, List, Generator, Any
from .session_manager import SessionManager
from collections.abc import AsyncGenerator
from google.adk.events import Event, EventActions

logger = logging.getLogger(__name__)

class LLMOrchestrator:
    def __init__(self, project_id: str, location: str, resource_id: str, session_timeout_minutes: int = 60):
        # Cache local de sesiones activas para optimizar performance
        self._user_sessions_cache: Dict[str, Dict[str, Any]] = {}  # {user_session_id: {vertex_session: session_data, last_activity: timestamp}}

        # Inicializar el cliente de Vertex AI con el nuevo patrón
        self.client = vertexai.Client(project=project_id, location=location)

        # Construir el nombre completo del recurso
        resource_name = f"projects/{project_id}/locations/{location}/reasoningEngines/{resource_id}"

        # Obtener el agente usando el nuevo patrón client-based
        self.remote_app = self.client.agent_engines.get(name=resource_name)

        # Inicializar SessionManager para gestión de sesiones en la nube
        self.session_manager = SessionManager(
            project_id=project_id,
            location=location,
            app_name=resource_id  # El AGENT_ENGINE_ID
        )

        self.session_timeout = session_timeout_minutes * 60  # Convertir a segundos
        logger.info(f"Conectado al agente remoto: {resource_name}")
        logger.info(f"SessionManager inicializado con timeout: {session_timeout_minutes} minutos")

    async def get_user_session(self, session_id: str) -> Optional[Any]:
        """Obtiene la sesión de usuario existente desde Vertex AI y actualiza timestamp local"""
        # Verificar primero en cache local
        if session_id in self._user_sessions_cache:
            cache_entry = self._user_sessions_cache[session_id]

            # Verificar si no ha expirado
            if time.time() - cache_entry['last_activity'] <= self.session_timeout:
                cache_entry['last_activity'] = time.time()
                return cache_entry['vertex_session']
            else:
                # Cache expirado, remover
                logger.info(f"Cache de sesión {session_id} expirado, obteniendo de Vertex AI")
                del self._user_sessions_cache[session_id]

        # Obtener desde Vertex AI Session Service
        try:
            vertex_session = await self.session_manager.get_session(
                user_id=session_id,
                session_id=session_id
            )

            if vertex_session:
                # Actualizar cache
                self._user_sessions_cache[session_id] = {
                    'vertex_session': vertex_session,
                    'last_activity': time.time()
                }
                return vertex_session

            return None

        except Exception as e:
            logger.error(f"Error obteniendo sesión {session_id}: {e}")
            return None

    async def user_session_exists(self, session_id: str) -> bool:
        """Verifica si existe una sesión de usuario válida en Vertex AI"""
        session = await self.get_user_session(session_id)
        return session is not None
        
    async def user_session_reset(self, session_id: str) -> None:
        """Reinicia una sesión de usuario eliminando la existente y creando una nueva"""
        try:
            # Eliminar la sesión existente en Vertex AI
            await self.user_session_cleanup(session_id)

            # Crear nueva sesión
            await self.user_session_create(session_id)

            logger.info(f"Sesión {session_id} reseteada exitosamente")

        except Exception as e:
            logger.error(f"Error reseteando sesión {session_id}: {e}")
            raise

    async def user_session_create(self, session_id: Optional[str] = None) -> str:
        """Crea una nueva sesión en Vertex AI y devuelve el session_id"""
        if session_id is None:
            session_id = str(uuid.uuid4())

        logger.info(f"Creando nueva sesión en Vertex AI: {session_id}")

        try:
            # Crear sesión en Vertex AI con estado inicial
            initial_state = {
                'conversation_metadata': {
                    'user_id': session_id,
                    'session_type': 'chat',
                    'created_at': time.time()
                }
            }

            vertex_session = await self.session_manager.create_session(
                user_id=session_id,
                initial_state=initial_state
            )

            if vertex_session is None:
                raise ValueError("No se pudo crear la sesión en Vertex AI")

            # Actualizar cache local
            self._user_sessions_cache[session_id] = {
                'vertex_session': vertex_session,
                'last_activity': time.time()
            }

            logger.info(f"Sesión creada exitosamente en Vertex AI: {session_id}")

        except Exception as e:
            logger.error(f"Error al crear sesión en Vertex AI: {str(e)}")
            raise

        return session_id

    async def user_session_cleanup(self, session_id: str) -> None:
        """Limpia una sesión específica tanto del cache como de Vertex AI"""
        try:
            # Remover del cache local
            if session_id in self._user_sessions_cache:
                del self._user_sessions_cache[session_id]
                logger.info(f"Sesión {session_id} removida del cache local")

            # Eliminar de Vertex AI
            deleted = await self.session_manager.delete_session(
                user_id=session_id,
                session_id=session_id
            )

            if deleted:
                logger.info(f"Sesión {session_id} eliminada de Vertex AI")
            else:
                logger.warning(f"No se pudo eliminar sesión {session_id} de Vertex AI")

        except Exception as e:
            logger.error(f"Error limpiando sesión {session_id}: {e}")
    
    def cleanup_expired_sessions(self) -> int:
        """Limpia sesiones expiradas del cache local (las sesiones en Vertex AI persisten)"""
        current_time = time.time()
        expired_sessions = []

        for session_id, session_data in self._user_sessions_cache.items():
            if current_time - session_data['last_activity'] > self.session_timeout:
                expired_sessions.append(session_id)

        for session_id in expired_sessions:
            del self._user_sessions_cache[session_id]
            logger.info(f"Sesión {session_id} removida del cache por expiración")

        return len(expired_sessions)

    async def get_session_stats(self, include_vertex_ai: bool = True) -> Dict[str, Any]:
        """
        Obtiene estadísticas completas de sesiones (cache local + Vertex AI).

        Args:
            include_vertex_ai: Si True, incluye estadísticas de todas las sesiones en Vertex AI

        Returns:
            Dict con estadísticas de cache local y opcionalmente Vertex AI
        """
        current_time = time.time()
        active_sessions = 0
        expired_sessions = 0

        # Estadísticas del cache local
        for session_data in self._user_sessions_cache.values():
            if current_time - session_data['last_activity'] > self.session_timeout:
                expired_sessions += 1
            else:
                active_sessions += 1

        stats = {
            'cache': {
                'total_sessions_in_cache': len(self._user_sessions_cache),
                'active_sessions_in_cache': active_sessions,
                'expired_sessions_in_cache': expired_sessions,
                'session_timeout_minutes': self.session_timeout / 60
            }
        }

        # Opcionalmente obtener stats de Vertex AI
        if include_vertex_ai:
            try:
                # Obtener todas las sesiones de todos los usuarios en cache
                all_vertex_sessions = []
                user_sessions_by_user = {}

                for session_id in self._user_sessions_cache.keys():
                    try:
                        sessions = await self.session_manager.list_sessions(user_id=session_id)
                        all_vertex_sessions.extend(sessions)
                        user_sessions_by_user[session_id] = len(sessions)
                    except Exception as e:
                        logger.warning(f"No se pudieron obtener sesiones para user {session_id}: {e}")

                # Calcular estadísticas de Vertex AI
                stats['vertex_ai'] = {
                    'total_sessions_in_vertex': len(all_vertex_sessions),
                    'users_with_sessions': len(user_sessions_by_user),
                    'avg_sessions_per_user': (
                        sum(user_sessions_by_user.values()) / len(user_sessions_by_user)
                        if user_sessions_by_user else 0
                    ),
                    'sessions_by_user': user_sessions_by_user
                }

                # Analizar estados de sesiones
                if all_vertex_sessions:
                    session_states = []
                    for sess in all_vertex_sessions:
                        if hasattr(sess, 'state') and sess.state:
                            session_states.append(sess.state)

                    stats['vertex_ai']['sessions_with_state'] = len(session_states)
                    stats['vertex_ai']['sessions_without_state'] = len(all_vertex_sessions) - len(session_states)

            except Exception as e:
                logger.error(f"Error obteniendo stats de Vertex AI: {e}", exc_info=True)
                stats['vertex_ai'] = {
                    'error': str(e),
                    'available': False
                }

        return stats

    async def _update_session_state(
        self,
        remote_session: Any,
        state_delta: Dict[str, Any]
    ) -> None:
        """
        Actualiza el estado de la sesión con metadata adicional usando state_delta.

        IMPORTANTE: Esto NO es necesario para mantener el contexto de la conversación.
        Solo usar para metadata adicional (preferencias, métricas, info de negocio).

        Args:
            remote_session: Objeto Session de Vertex AI
            state_delta: Diccionario con cambios de estado a aplicar
        """
        try:
            # Crear evento con actions que contiene el state_delta
            actions_with_update = EventActions(state_delta=state_delta)

            # Crear un evento del sistema con el state_delta
            system_event = Event(
                invocation_id=str(uuid.uuid4()),  # ID único para este evento
                author="system",  # Autor del evento
                actions=actions_with_update,  # Acciones con el state_delta
                timestamp=time.time()  # Timestamp del evento
            )

            # Append el evento a la sesión usando session_service
            await self.session_manager.session_service.append_event(
                remote_session,
                system_event
            )

            logger.info(f"Estado de sesión actualizado con keys: {list(state_delta.keys())}")

        except Exception as e:
            logger.error(f"Error actualizando estado de sesión: {e}", exc_info=True)
            # No propagar el error - la conversación puede continuar sin metadata adicional

    def _extract_response_text(self, response_events):
        """Extrae texto de respuesta y busca imágenes en los eventos"""
        response_text = ""
        image_data = []
        
        for event in response_events:
            # Buscar texto en las partes del contenido
            if 'content' in event and 'parts' in event['content']:
                for part in event['content']['parts']:
                    if 'text' in part:
                        response_text += part['text'] + "\n"

            if 'actions' in event and 'artifact_delta' in event['actions']:
                artifacts = event['actions']['artifact_delta']
                print("artifact delta", artifacts)
                for artifact_name, artifact_value in artifacts.items():
                    print("artifact_name", artifact_name)
                    image_data.append(artifact_name)
        
        if image_data:
            # Si encontramos una imagen, la devolvemos junto con el texto
            return {
                "text": response_text.strip(),
                "image": image_data  # Esto sería los datos binarios de la imagen
            }
        
        return response_text.strip()

    def _process_single_event(self, event: dict):
        """Procesa un solo evento del stream"""
        
        # Verificar si el evento tiene la estructura esperada
        if ('content' in event and 
            'parts' in event['content'] and 
            isinstance(event['content']['parts'], list) and 
            len(event['content']['parts']) > 0):
            
            # Obtener la primera parte (puede haber múltiples partes)
            first_part = event['content']['parts'][0]
            
            # Procesar texto si está presente
            if 'text' in first_part and first_part['text']:
                text_part: str = first_part['text']
                print(f"EVENTO DE TEXTO ===> {text_part}")
                return {
                    "type": "text_chunk",
                    "content": text_part,
                    "metadata": {
                        "role": event.get('content', {}).get('role', 'unknown'),
                        "thought_signature": first_part.get('thought_signature', '')
                    }
                }
            
            # Procesar imagen si está presente (ajusta según la estructura real de imágenes)
            if 'image' in first_part and first_part['image']:
                return {
                    "type": "image",
                    "content": first_part.get('text', ''),
                    "image": first_part['image'],
                    "metadata": {
                        "role": event.get('content', {}).get('role', 'unknown'),
                        "thought_signature": first_part.get('thought_signature', '')
                    }
                }

            if 'function_call' in first_part and first_part['function_call']:
                function_call_part: dict = first_part['function_call']

                function_name: str = function_call_part["name"]
                function_args: dict = function_call_part["args"]

                if function_name == "transfer_to_agent":
                    print(f"EVENTO DE TRANSFERENCIA DE AGENTE ===> {function_name}. ARGS ===> {function_args}")
                    return

                print(f"EVENTO DE LLAMADO A FUNCION ===> {function_name}. ARGS ===> {function_args}")
                return

            if 'function_response' in first_part and first_part['function_response']:
                function_response_part: dict = first_part['function_response']

                function_name: str = function_response_part["name"]
                function_response = function_response_part["response"]

                print(f"EVENTO DE RESPUESTA DE FUNCION ===> {function_name}. RESPUESTA ===> {function_response}")
                return None

        print(f"Evento no reconocido: {event}")
        
        # Otros tipos de eventos o estructura no reconocida
        return None
    
    def process_message(self, session_id: str, user_input: str) -> Dict[str, Any]:
        """Envía un mensaje al agente ADK y procesa la respuesta"""
        if not self.user_session_exists(session_id):
            session_id = self.user_session_create()
        
        remote_session = self.get_user_session(session_id)
        
        # Enviar mensaje al agente remoto
        response_events = []
        try:
            for event in self.remote_app.stream_query(
                user_id=session_id,
                session_id=remote_session['id'],
                message=user_input,
            ):
                print("EVENT ===> ", event)
                response_events.append(event)
            
            # Extraer respuesta (puede incluir texto e imagen)
            response = self._extract_response_text(response_events)
            
            if isinstance(response, dict) and 'image' in response:
                # Si hay imagen, devolverla junto con el texto
                return {
                    "type": "ai",
                    "content": response["text"],
                    "contentType": "img",
                    "image": response["image"],
                    "metadata": {}
                }
            else:
                # Solo texto
                return {
                    "type": "ai",
                    "content": response,
                    "metadata": {}
                }
                
        except Exception as e:
            print(f"Error en process_message: {e}")
            return {
                "type": "error",
                "data": "Lo siento, ocurrió un error al procesar tu mensaje",
                "metadata": {"error": str(e)}
            }

    async def process_message_stream(
        self,
        session_id: str,
        user_input: str,
        images: Optional[List[Dict[str, Any]]] = None
    ) -> AsyncGenerator[dict[str, str], None]:
        """
        Envía un mensaje al agente ADK y streamea eventos en tiempo real, soportando múltiples imágenes.

        Args:
            session_id: ID de la sesión
            user_input: Texto del usuario
            images: Lista de diccionarios con información de imágenes
                    Formato: [
                        {
                            "data": bytes,
                            "mime_type": str,
                            "display_name": str (opcional)
                        },
                        ...
                    ]
        """
        print("VERIFICACION DE SESION")
        # Verificar o crear sesión en Vertex AI
        session_exists = await self.user_session_exists(session_id)
        if not session_exists:
            print("SESSION NO EXISTENTE")
            
            session_id = await self.user_session_create(session_id)

        print("USER SESSION")

        remote_session = await self.get_user_session(session_id)

        print("SESSION EMPIEZA")

        try:
            parts = []

            # Agregar texto si se proporciona
            if user_input:
                parts.append({"text": user_input})

            # Agregar múltiples imágenes si se proporcionan
            if images:
                for img in images:
                    if not img.get("data"):
                        continue  # Saltar imágenes sin data

                    # Formato 1: Intentar formato similar al texto pero con datos de imagen
                    image_dict = {
                        "inline_data": {
                            "data": base64.b64encode(img["data"]).decode(),
                            "mime_type": img.get("mime_type", "image/jpeg"),
                            "display_name": img.get("display_name", "image")
                        }
                    }
                    parts.append(image_dict)
                    logger.info(f"Enviando imagen: {img.get('display_name', 'sin_nombre')}")

            # Validar que tenemos al menos una parte
            if not parts:
                raise ValueError("Se debe proporcionar al menos texto o una imagen")

            # Creando el content object
            content_message = {
                "parts": parts,
                "role": "user"
            }

            # remote_session es un objeto Session, no un dict
            session_vertex_id = remote_session.id if hasattr(remote_session, 'id') else None

            # Streamear eventos del agente remoto con el mensaje multimodal
            logger.info(f"Enviando query a Agent Engine con session_id: {session_vertex_id}")

            for event in self.remote_app.stream_query(
                user_id=session_id,
                session_id=session_vertex_id,
                message=content_message
            ):
                processed_event = self._process_single_event(event)
                if processed_event:
                    yield processed_event

            # ========== EJEMPLO DE STATE DELTA (OPCIONAL) ==========
            # Actualizar metadata adicional de la sesión DESPUÉS del stream
            # Esto NO es necesario para mantener el contexto de conversación
            # Solo usar para guardar información adicional como:
            # - Preferencias de usuario
            # - Métricas de la conversación
            # - Información de negocio

            state_delta = {
                'user_language': 'es',  # Ejemplo: idioma del usuario
                'user_timezone': 'America/Mexico_City',  # Ejemplo: zona horaria
                'last_interaction_time': time.time(),  # Timestamp última interacción
                'message_count': 1  # Contador de mensajes (deberías incrementarlo)
            }

            # Actualizar el estado de la sesión con la metadata
            await self._update_session_state(remote_session, state_delta)
            # ========================================================

        except Exception as e:
            logger.error(f"Error en process_message_stream: {e}")
            yield {
                "type": "error",
                "content": "Lo siento, ocurrió un error al procesar tu mensaje",
                "metadata": {"error": str(e)}
            }

    async def get_full_history(self, session_id: str) -> List[Dict[str, Any]]:
        """Obtiene el historial de la conversación"""
        session_exists = await self.user_session_exists(session_id)
        if not session_exists:
            return []

        # ADK no proporciona historial completo directamente,
        # pero ahora las sesiones persisten en Vertex AI
        return [{
            "type": "info",
            "content": "Historial gestionado por Vertex AI Session Service",
            "metadata": {}
        }]