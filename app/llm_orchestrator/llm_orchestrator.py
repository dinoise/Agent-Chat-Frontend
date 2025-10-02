import uuid
import time
import base64

from typing import Any, Dict, Optional, List, Generator, Any
import vertexai

class LLMOrchestrator:
    def __init__(self, project_id: str, location: str, resource_id: str, session_timeout_minutes: int = 60):
        self._user_sessions: Dict[str, Dict[str, Any]] = {}  # {session_id: {data: session_data, last_activity: timestamp}}

        # Inicializar el cliente de Vertex AI con el nuevo patrón
        self.client = vertexai.Client(project=project_id, location=location)

        # Construir el nombre completo del recurso
        resource_name = f"projects/{project_id}/locations/{location}/reasoningEngines/{resource_id}"

        # Obtener el agente usando el nuevo patrón client-based
        self.remote_app = self.client.agent_engines.get(name=resource_name)

        self.session_timeout = session_timeout_minutes * 60  # Convertir a segundos
        print(f"Conectado al agente remoto: {resource_name}")

    def get_user_session(self, session_id: str) -> Optional[Any]:
        """Obtiene la sesión de usuario existente y actualiza timestamp"""
        if not self.user_session_exists(session_id):
            return None
        
        self._user_sessions[session_id]['last_activity'] = time.time()
        return self._user_sessions[session_id]['data']
    
    def user_session_exists(self, session_id: str) -> bool:
        """Verifica si existe una sesión de usuario válida (no expirada)"""
        if session_id not in self._user_sessions:
            return False
        
        # Verificar si la sesión ha expirado
        session_data = self._user_sessions[session_id]
        if time.time() - session_data['last_activity'] > self.session_timeout:
            print(f"Sesión {session_id} ha expirado, eliminando...")
            self.user_session_cleanup(session_id)
            return False
        
        return True
        
    def user_session_reset(self, session_id: str) -> None:
        """Reinicia una sesión de usuario"""
        if not self.user_session_exists(session_id):
            return
        
        # Eliminar la sesión existente y crear una nueva
        self.user_session_cleanup(session_id)
        
        # Crear nueva sesión
        new_remote_session = self._create_adk_session(session_id)
        self._user_sessions[session_id] = {
            'data': new_remote_session,
            'last_activity': time.time(),
            'created_at': time.time()
        }

    def user_session_create(self) -> str:
        """Crea una nueva sesión y devuelve el session_id"""
        session_id = str(uuid.uuid4())
        print(f"Creando nueva sesión ADK: {session_id}")
        
        try:
            remote_session = self._create_adk_session(session_id)
            if remote_session is None:
                raise ValueError("No se pudo crear la sesión remota")
            
            self._user_sessions[session_id] = {
                'data': remote_session,
                'last_activity': time.time(),
                'created_at': time.time()
            }
            
        except Exception as e:
            print("Error al crear sesión ADK:", str(e))
            raise
        
        return session_id
    
    def user_session_cleanup(self, session_id: str) -> None:
        """Limpia una sesión específica"""
        if session_id in self._user_sessions:
            # Aquí podrías agregar lógica para cerrar la sesión en ADK si es necesario
            del self._user_sessions[session_id]
            print(f"Sesión {session_id} limpiada")
    
    def cleanup_expired_sessions(self) -> int:
        """Limpia todas las sesiones expiradas y devuelve el número de sesiones limpiadas"""
        current_time = time.time()
        expired_sessions = []
        
        for session_id, session_data in self._user_sessions.items():
            if current_time - session_data['last_activity'] > self.session_timeout:
                expired_sessions.append(session_id)
        
        for session_id in expired_sessions:
            self.user_session_cleanup(session_id)
        
        return len(expired_sessions)
    
    def get_session_stats(self) -> Dict[str, Any]:
        """Obtiene estadísticas de las sesiones"""
        current_time = time.time()
        active_sessions = 0
        expired_sessions = 0
        
        for session_data in self._user_sessions.values():
            if current_time - session_data['last_activity'] > self.session_timeout:
                expired_sessions += 1
            else:
                active_sessions += 1
        
        return {
            'total_sessions': len(self._user_sessions),
            'active_sessions': active_sessions,
            'expired_sessions': expired_sessions,
            'session_timeout_minutes': self.session_timeout / 60
        }
    
    def _create_adk_session(self, session_id: str) -> Any:
        """Crea una sesión en el agente remoto de ADK"""
        remote_session = self.remote_app.create_session(user_id=session_id)
        return remote_session
        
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

    def process_message_stream(
        self,
        session_id: str,
        user_input: str,
        images: Optional[List[Dict[str, Any]]] = None
    ) -> Generator[dict[str, Any], Any, None]:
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
        if not self.user_session_exists(session_id):
            session_id = self.user_session_create()
        
        remote_session = self.get_user_session(session_id)
        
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
                    print(f"Enviando imagen en formato dict: {img.get('display_name', 'sin_nombre')}")
            
            # Validar que tenemos al menos una parte
            if not parts:
                raise ValueError("Se debe proporcionar al menos texto o una imagen")
            
            # Creando el content object
            content_message = {
                "parts": parts,
                "role": "user"
            }
            
            # Streamear eventos del agente remoto con el mensaje multimodal
            for event in self.remote_app.stream_query(
                user_id=session_id,
                session_id=remote_session['id'],
                message=content_message,
            ):
                processed_event = self._process_single_event(event)
                if processed_event:
                    yield processed_event
                    
        except Exception as e:
            print(f"Error en process_message_stream: {e}")
            yield {
                "type": "error",
                "content": "Lo siento, ocurrió un error al procesar tu mensaje",
                "metadata": {"error": str(e)}
            }

    def get_full_history(self, session_id: str) -> List[Dict[str, Any]]:
        """Obtiene el historial de la conversación"""
        if not self.user_session_exists(session_id):
            return []
        
        # ADK no proporciona historial completo directamente, 
        return [{
            "type": "info",
            "content": "El historial completo no está disponible con ADK",
            "metadata": {}
        }]