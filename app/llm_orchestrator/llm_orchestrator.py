import uuid
import time
import base64
import asyncio
import vertexai

from typing import Any, Dict, Optional, List, Any
from collections.abc import AsyncGenerator
from google.adk.events import Event, EventActions
from google.adk.sessions.session import Session

from core import get_logger
from .session_manager import SessionManager

logger = get_logger(__name__)

class LLMOrchestrator:
    def __init__(self, project_id: str, location: str, resource_id: str):
        """
        Inicializa el orquestador LLM.

        Sin cache - siempre consulta Vertex AI para estado actualizado en tiempo real.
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

        # Tracking de streams activos por session_id
        # {session_id: {"task": Task, "cancelled": Event}}
        self.active_streams: Dict[str, Dict[str, Any]] = {}
        self.streams_lock = asyncio.Lock()

        logger.info(f"Conectado al agente remoto: {resource_name}")
        logger.info(f"SessionManager inicializado - Sin cache, siempre consulta Vertex AI")

    async def get_user_session(self, user_id: str, session_id: str) -> Optional[Any]:
        """
        Obtiene la sesión de usuario directamente desde Vertex AI (sin cache).

        Args:
            user_id: UUID del usuario (del JavaScript)
            session_id: ID numérico de la sesión de Vertex AI

        Returns:
            Session object de Vertex AI con estado actualizado
        """
        try:
            # Obtener directamente de Vertex AI - sin cache
            vertex_session = await self.session_manager.get_session(
                user_id=user_id,
                session_id=session_id
            )

            if vertex_session:
                logger.debug(f"Sesión {session_id} obtenida de Vertex AI")
            else:
                logger.warning(f"Sesión {session_id} no encontrada en Vertex AI")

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
        
    async def get_conversation_history(self, user_id: str, session_id: str) -> List[Dict[str, Any]]:
        session_exists: bool = await self.user_session_exists(user_id=user_id, session_id=session_id)
        if not session_exists:
            return []

        events: List[Event] = await self.session_manager.get_conversation_history(session_id=session_id, user_id=user_id)
        
        formatted_history: List[Dict[str, Any]] = await self._get_formatted_conversation_history(events)

        return formatted_history
    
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

    async def user_session_create(self, user_id: str) -> tuple[str, Session]:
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

            logger.info(f"Sesión creada exitosamente - user_id: {user_id}, session_id: {session_id}")

            return session_id, vertex_session

        except Exception as e:
            logger.error(f"Error al crear sesión en Vertex AI: {str(e)}")
            raise

    async def user_session_cleanup(self, user_id: str, session_id: str) -> None:
        """
        Elimina una sesión de Vertex AI.

        Args:
            user_id: UUID del usuario (del JavaScript)
            session_id: ID numérico de la sesión de Vertex AI
        """
        try:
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

    async def cancel_active_stream(self, session_id: str) -> bool:
        """
        Cancela el stream activo para una sesión específica.

        Args:
            session_id: ID de la sesión cuyo stream se debe cancelar

        Returns:
            True si se canceló un stream, False si no había ninguno activo
        """
        async with self.streams_lock:
            if session_id not in self.active_streams:
                logger.debug(f"No hay stream activo para cancelar - session: {session_id}")
                return False

            stream_info = self.active_streams[session_id]
            cancelled_event = stream_info.get("cancelled")
            task = stream_info.get("task")

            if cancelled_event:
                # Señalizar cancelación
                cancelled_event.set()
                logger.info(f"Stream cancelado para session {session_id}")

            if task and not task.done():
                # Cancelar el task si aún está corriendo
                task.cancel()
                logger.debug(f"Task cancelado para session {session_id}")

            # Remover del tracking
            del self.active_streams[session_id]
            return True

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

    async def _get_formatted_conversation_history(self, events: List[Event]) -> List[Dict[str, Any]]:
        """
        Obtiene el historial de conversación formateado en una estructura legible.

        Filtra eventos internos del sistema (function_call, function_response, eventos sin contenido)
        y solo retorna eventos con contenido relevante para mostrar al usuario.

        Maneja eventos con múltiples parts (puede tener texto + imágenes + function_call en el mismo evento).

        Args:
            events: Lista de objetos Event del historial de sesión

        Returns:
            Lista de mensajes formateados con rol, contenido e imágenes (solo eventos relevantes)
        """
        try:
            formatted_history = []

            for event in events:
                author = getattr(event, 'author', 'unknown')
                event_id = getattr(event, 'id', None)
                timestamp = getattr(event, 'timestamp', None)
                invocation_id = getattr(event, 'invocation_id', None)

                # Acumuladores para analizar el evento completo
                content_text = ""
                images = []
                has_text = False
                has_images = False
                has_function_call = False
                has_function_response = False
                function_names = []

                # 1. Verificar si el evento tiene content y parts
                if not (hasattr(event, 'content') and event.content and hasattr(event.content, 'parts')):
                    # Evento sin contenido (ej: eventos de sistema vacíos)
                    logger.debug(f"Evento filtrado (sin content.parts) - ID: {event_id}, Author: {author}")
                    continue

                # 2. Si content_parts está vacío, filtrar
                if len(event.content.parts) == 0:
                    logger.debug(f"Evento filtrado (content.parts vacío) - ID: {event_id}, Author: {author}")
                    continue

                # 3. Procesar cada part del evento
                for part in event.content.parts:
                    # Extraer texto si existe
                    if hasattr(part, 'text') and part.text:
                        content_text += part.text
                        has_text = True

                    # Extraer imágenes si existen
                    if hasattr(part, 'inline_data') and part.inline_data:
                        inline = part.inline_data
                        image_data = getattr(inline, 'data', None)
                        mime_type = getattr(inline, 'mime_type', 'image/jpeg')

                        if image_data:
                            # Convertir bytes a base64 para enviar al frontend
                            if isinstance(image_data, bytes):
                                image_base64 = base64.b64encode(image_data).decode('utf-8')
                            else:
                                # Ya es string base64
                                image_base64 = image_data

                            images.append({
                                'data': image_base64,
                                'mime_type': mime_type
                            })
                            has_images = True
                            logger.debug(f"Imagen extraída - Event: {event_id}, MIME: {mime_type}, Size: {len(image_data)}")

                    # Detectar function calls (no agregamos al contenido, solo logging)
                    if hasattr(part, 'function_call') and part.function_call:
                        has_function_call = True
                        func_name = getattr(part.function_call, 'name', 'unknown')
                        function_names.append(f"call:{func_name}")

                    # Detectar function responses (no agregamos al contenido, solo logging)
                    if hasattr(part, 'function_response') and part.function_response:
                        has_function_response = True
                        func_name = getattr(part.function_response, 'name', 'unknown')
                        function_names.append(f"response:{func_name}")

                # 4. Decidir si agregar el evento al historial
                # Agregamos eventos que tengan texto O imágenes
                if has_text or has_images:
                    event_data = {
                        'role': author,
                        'content': content_text.strip() if content_text else '',
                        'timestamp': timestamp,
                        'invocation_id': invocation_id,
                        'event_id': event_id,
                    }

                    # Agregar imágenes si existen
                    if has_images:
                        event_data['images'] = images

                    formatted_history.append(event_data)

                    # Log si el evento tiene funciones además de texto/imágenes
                    if function_names:
                        logger.debug(
                            f"Evento con contenido + funciones - ID: {event_id}, "
                            f"Text: {has_text}, Images: {len(images)}, Functions: {', '.join(function_names)}"
                        )
                else:
                    # Filtrar eventos sin texto ni imágenes
                    event_type = 'empty'
                    if has_function_call or has_function_response:
                        event_type = 'functions_only'

                    logger.debug(
                        f"Evento filtrado ({event_type}) - ID: {event_id}, Author: {author}, "
                        f"Functions: {', '.join(function_names) if function_names else 'none'}"
                    )

            logger.info(
                f"Historial formateado: {len(formatted_history)} mensajes "
                f"(de {len(events)} eventos totales)"
            )
            return formatted_history

        except Exception as e:
            logger.error(f"Error formateando historial: {e}", exc_info=True)
            return []
        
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
                logger.debug(f"Artifact delta: {artifacts}")
                for artifact_name, artifact_value in artifacts.items():
                    logger.debug(f"Artifact name: {artifact_name}")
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
                logger.debug(f"Evento de texto: {text_part}")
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
                    logger.info(f"Transferencia de agente: {function_name}, args: {function_args}")
                    return

                logger.info(f"Llamado a función: {function_name}, args: {function_args}")
                return

            if 'function_response' in first_part and first_part['function_response']:
                function_response_part: dict = first_part['function_response']

                function_name: str = function_response_part["name"]
                function_response = function_response_part["response"]

                logger.debug(f"Respuesta de función: {function_name}, respuesta: {function_response}")
                return None

        logger.warning(f"Evento no reconocido: {event}")
        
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
                logger.debug(f"Evento recibido: {event}")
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
            logger.error(f"Error en process_message: {e}", exc_info=True)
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
    ) -> AsyncGenerator[dict[str, str | dict[str, str]], Any]:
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
        logger.debug(f"Verificación de sesión - user_id: {user_id}, session_id: {session_id}")
        # Obtener o crear sesión en Vertex AI
        remote_session = await self.get_user_session(user_id, session_id)

        # Variable para trackear el session_id efectivo (puede cambiar si se crea nueva sesión)
        effective_session_id = session_id

        if not remote_session:
            logger.info("Sesión no existe, creando nueva sesión")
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

            # Actualizar el session_id efectivo
            effective_session_id = new_session_id

            # Retornar el nuevo session_id al frontend
            yield {
                "type": "session_created",
                "content": "",
                "metadata": {"session_id": new_session_id}
            }

        logger.debug("Sesión obtenida, iniciando stream")

        # Crear evento de cancelación para este stream
        cancelled_event = asyncio.Event()

        # Registrar el stream como activo
        async with self.streams_lock:
            self.active_streams[effective_session_id] = {
                "task": asyncio.current_task(),
                "cancelled": cancelled_event
            }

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
                # Verificar si el stream fue cancelado
                if cancelled_event.is_set():
                    logger.info(f"Stream cancelado para session {effective_session_id}, deteniendo procesamiento")
                    break

                processed_event = self._process_single_event(event)
                if processed_event:
                    yield processed_event

            # ========== EJEMPLO DE STATE DELTA (OPCIONAL) - COMENTADO ==========
            # Actualizar metadata adicional de la sesión DESPUÉS del stream
            # Esto NO es necesario para mantener el contexto de conversación
            # Solo usar para guardar información adicional como:
            # - Preferencias de usuario
            # - Métricas de la conversación
            # - Información de negocio
            #
            # NOTA: Esto genera warnings en Vertex AI porque "system" no es un agente reconocido
            # Si necesitas guardar metadata, usa el state de las tools en lugar de eventos system

            # if remote_session:  # Solo actualizar si la sesión existe
            #     state_delta = {
            #         'user_language': 'es',  # Ejemplo: idioma del usuario
            #         'user_timezone': 'America/Mexico_City',  # Ejemplo: zona horaria
            #         'last_interaction_time': time.time(),  # Timestamp última interacción
            #     }
            #
            #     # Actualizar el estado de la sesión con la metadata
            #     await self._update_session_state(remote_session, state_delta)
            # ===================================================================

        except asyncio.CancelledError:
            # El stream fue cancelado por el task
            logger.info(f"Stream cancelado externamente para session {effective_session_id}")
            # Propagar la cancelación para que se maneje correctamente
            raise
        except Exception as e:
            logger.error(f"Error en process_message_stream: {e}")
            yield {
                "type": "error",
                "content": "Lo siento, ocurrió un error al procesar tu mensaje",
                "metadata": {"error": str(e)}
            }
        finally:
            # Limpiar el stream del tracking
            async with self.streams_lock:
                if effective_session_id in self.active_streams:
                    del self.active_streams[effective_session_id]
                    logger.debug(f"Stream removido del tracking - session: {effective_session_id}")
