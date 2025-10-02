import uuid
import time
import base64
import logging
import vertexai

from typing import Any, Dict, Optional, List, Any
from .session_manager import SessionManager
from collections.abc import AsyncGenerator
from google.adk.events import Event, EventActions

logger = logging.getLogger(__name__)

class LLMOrchestrator:
    def __init__(self, project_id: str, location: str, resource_id: str):
        """
        Inicializa el orquestador LLM.

        Usa un cache temporal muy pequeño solo para sesiones recién creadas,
        para evitar problemas de eventual consistency en Vertex AI.
        """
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

        # Cache temporal para sesiones (evita eventual consistency de Vertex AI)
        # Guarda sesiones por 30 minutos de inactividad
        self._session_cache: Dict[str, tuple[Any, float]] = {}  # {session_id: (session_obj, last_access_timestamp)}

        logger.info(f"Conectado al agente remoto: {resource_name}")
        logger.info(f"SessionManager inicializado")

    async def get_user_session(self, user_id: str, session_id: str) -> Optional[Any]:
        """
        Obtiene la sesión de usuario desde cache o Vertex AI.

        Args:
            user_id: UUID del usuario (del JavaScript)
            session_id: ID numérico de la sesión de Vertex AI
        """
        try:
            current_time = time.time()

            # Verificar cache usando session_id como clave
            if session_id in self._session_cache:
                session_obj, last_access = self._session_cache[session_id]
                # Cache válido por 30 minutos (1800 segundos)
                if current_time - last_access < 1800:
                    # Actualizar timestamp de último acceso
                    self._session_cache[session_id] = (session_obj, current_time)
                    logger.debug(f"Sesión {session_id} obtenida desde cache")
                    return session_obj
                else:
                    # Cache expirado, limpiar
                    logger.debug(f"Cache expirado para sesión {session_id}")
                    del self._session_cache[session_id]

            # Si no está en cache, obtener de Vertex AI
            vertex_session = await self.session_manager.get_session(
                user_id=user_id,
                session_id=session_id
            )

            # Si se encontró, guardar en cache
            if vertex_session:
                self._session_cache[session_id] = (vertex_session, current_time)
                logger.debug(f"Sesión {session_id} obtenida de Vertex AI y cacheada")

            return vertex_session

        except Exception as e:
            logger.error(f"Error obteniendo sesión {session_id}: {e}")
            return None

    async def user_session_exists(self, user_id: str, session_id: str) -> bool:
        """
        Verifica si existe una sesión de usuario válida en Vertex AI.

        Args:
            user_id: UUID del usuario (del JavaScript)
            session_id: ID numérico de la sesión de Vertex AI
        """
        session = await self.get_user_session(user_id, session_id)
        return session is not None
        
    async def user_session_reset(self, user_id: str, session_id: str) -> tuple[str, Any]:
        """
        Reinicia una sesión de usuario eliminando la existente y creando una nueva.

        Args:
            user_id: UUID del usuario (del JavaScript)
            session_id: ID numérico de la sesión de Vertex AI a eliminar

        Returns:
            Tuple con (nuevo_session_id, session_object)
        """
        try:
            # Eliminar la sesión existente en Vertex AI
            await self.user_session_cleanup(user_id, session_id)

            # Crear nueva sesión para el mismo usuario
            new_session_id, new_session = await self.user_session_create(user_id)

            logger.info(f"Sesión {session_id} reseteada. Nueva sesión: {new_session_id}")

            return new_session_id, new_session

        except Exception as e:
            logger.error(f"Error reseteando sesión {session_id}: {e}")
            raise

    async def user_session_create(self, user_id: str) -> tuple[str, Any]:
        """
        Crea una nueva sesión en Vertex AI y devuelve (session_id numérico, session_object).

        Args:
            user_id: UUID del usuario (del JavaScript)

        Returns:
            Tuple con (session_id numérico de Vertex AI, session_object)
        """
        logger.info(f"Creando nueva sesión en Vertex AI para user_id: {user_id}")

        try:
            # Crear sesión en Vertex AI con estado inicial
            initial_state = {
                'conversation_metadata': {
                    'user_id': user_id,
                    'session_type': 'chat',
                    'created_at': time.time()
                }
            }

            # create_session ahora devuelve (session_id, session_object)
            session_id, vertex_session = await self.session_manager.create_session(
                user_id=user_id,
                initial_state=initial_state
            )

            if vertex_session is None:
                raise ValueError("No se pudo crear la sesión en Vertex AI")

            # Guardar en cache usando el session_id numérico de Vertex AI
            self._session_cache[session_id] = (vertex_session, time.time())
            logger.info(f"Sesión creada exitosamente - user_id: {user_id}, session_id: {session_id}")

            return session_id, vertex_session

        except Exception as e:
            logger.error(f"Error al crear sesión en Vertex AI: {str(e)}")
            raise

    async def user_session_cleanup(self, user_id: str, session_id: str) -> None:
        """
        Elimina una sesión de Vertex AI y del cache.

        Args:
            user_id: UUID del usuario (del JavaScript)
            session_id: ID numérico de la sesión de Vertex AI
        """
        try:
            # Eliminar del cache si existe
            if session_id in self._session_cache:
                del self._session_cache[session_id]

            deleted = await self.session_manager.delete_session(
                user_id=user_id,
                session_id=session_id
            )

            if deleted:
                logger.info(f"Sesión {session_id} eliminada de Vertex AI")
            else:
                logger.warning(f"No se pudo eliminar sesión {session_id} de Vertex AI")

        except Exception as e:
            logger.error(f"Error limpiando sesión {session_id}: {e}")
    
    async def get_session_stats(self) -> Dict[str, Any]:
        """
        Obtiene estadísticas de sesiones desde Vertex AI.

        Nota: Sin cache local, las estadísticas provienen directamente de Vertex AI.
        Para obtener estadísticas completas, sería necesario listar todas las sesiones
        de todos los usuarios, lo cual puede ser costoso.

        Returns:
            Dict con información básica del session manager
        """
        stats = {
            'session_manager': {
                'type': 'VertexAiSessionService',
                'stateless': True,
                'note': 'Sin cache local - todas las sesiones en Vertex AI'
            }
        }

        # Listar todas las sesiones de todos los usuarios sería costoso
        try:
            stats['vertex_ai'] = {
                'available': True,
                'note': 'Para obtener stats detalladas, especifica user_id'
            }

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
        user_id: str,
        session_id: str,
        user_input: str,
        images: Optional[List[Dict[str, Any]]] = None
    ) -> AsyncGenerator[dict[str, str], None]:
        """
        Envía un mensaje al agente ADK y streamea eventos en tiempo real, soportando múltiples imágenes.

        Args:
            user_id: UUID del usuario (del JavaScript)
            session_id: ID numérico de la sesión de Vertex AI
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
        print(f"VERIFICACION DE SESION - user_id: {user_id}, session_id: {session_id}")
        # Obtener o crear sesión en Vertex AI
        remote_session = await self.get_user_session(user_id, session_id)

        if not remote_session:
            print("SESSION NO EXISTE, CREANDO...")
            # Crear sesión y obtener el nuevo session_id numérico
            new_session_id, remote_session = await self.user_session_create(user_id)

            if not remote_session:
                error_msg = f"No se pudo crear sesión para user_id {user_id}"
                logger.error(error_msg)
                yield {
                    "type": "error",
                    "content": "Error al inicializar sesión",
                    "metadata": {"error": error_msg}
                }
                return

            # Retornar el nuevo session_id al frontend
            yield {
                "type": "session_created",
                "content": "",
                "metadata": {"session_id": new_session_id}
            }

        print("SESSION OBTENIDA, INICIANDO STREAM")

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
            logger.info(f"Enviando query a Agent Engine - user_id: {user_id}, session_id: {session_vertex_id}")

            for event in self.remote_app.stream_query(
                user_id=user_id,  # UUID del JavaScript
                session_id=session_vertex_id,  # ID numérico de Vertex AI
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

            if remote_session:  # Solo actualizar si la sesión existe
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