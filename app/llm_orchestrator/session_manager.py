from typing import Dict, Any, Optional, List
from google.adk.events.event import Event
from google.adk.sessions.base_session_service import ListSessionsResponse
from google.adk.sessions import VertexAiSessionService
from google.adk.sessions.session import Session

from core import get_logger

logger = get_logger(__name__)

class SessionManager:
    """Gestiona sesiones usando VertexAiSessionService para persistencia en la nube"""

    def __init__(self, project_id: str, location: str, app_name: str):
        """
        Inicializa el SessionManager

        Args:
            project_id: ID del proyecto de Google Cloud
            location: Ubicación del proyecto (ej: us-central1)
            app_name: ID del Agent Engine (AGENT_ENGINE_ID)
        """
        self.app_name = app_name
        self.project_id = project_id
        self.location = location

        # Inicializar VertexAiSessionService con project_id y location
        # según documentación oficial
        self.session_service = VertexAiSessionService(
            project_id,
            location
        )

        logger.info(f"SessionManager inicializado para app_name: {app_name}")

    async def get_conversation_history(self, session_id: str, user_id: str) -> List[Event]:
        """
        Obtiene el historial completo de conversaciones de una sesión
        
        Args:
            session_id: ID de la sesión de Vertex AI
            
        Returns:
            Lista de eventos (historial de conversación) ordenados cronológicamente
        """
        try:
            # Obtener la sesión específica por su ID
            session: Session | None = await self.session_service.get_session(
                app_name=self.app_name,
                session_id=session_id,
                user_id=user_id
            )

            if not session:
                return []

            # El historial está en session.events - lista cronológica de eventos
            events: List[Event] = session.events if hasattr(session, 'events') else []
                        
            logger.info(f"Obtenidos {len(events)} eventos del historial para session_id: {session_id}")
            return events
            
        except Exception as e:
            logger.error(f"Error obteniendo historial para session_id {session_id}: {e}", exc_info=True)
            raise

    async def create_session(
        self,
        user_id: str,
        initial_state: Optional[Dict[str, Any]] = None
    ) -> tuple[str, Session]:
        """
        Crea una nueva sesión en Vertex AI

        Args:
            user_id: Identificador único del usuario (UUID del JavaScript)
            initial_state: Estado inicial de la sesión (opcional)

        Returns:
            Tuple con (session_id numérico de Vertex AI, objeto Session)
        """
        try:
            if initial_state is None:
                initial_state = {
                    'conversation_metadata': {
                        'user_id': user_id,
                        'session_type': 'chat'
                    }
                }

            logger.info(f"Creando sesión para user_id: {user_id}")

            session: Session = await self.session_service.create_session(
                app_name=self.app_name,
                user_id=user_id,
                state=initial_state
            )

            # Session es un objeto, no un dict
            # El ID de Vertex AI es numérico (ej: 6797558565155373056)
            session_id = session.id if hasattr(session, 'id') else 'unknown'
            logger.info(f"Sesión creada exitosamente - user_id: {user_id}, session_id: {session_id}")

            return session_id, session
        except Exception as e:
            logger.error(f"Error creando sesión para user_id {user_id}: {e}", exc_info=True)
            raise

    async def get_session(self, user_id: str, session_id: str)  -> Session | None:
        """
        Obtiene una sesión existente

        Args:
            user_id: Identificador del usuario
            session_id: ID de la sesión

        Returns:
            Objeto Session o None si no existe
        """
        try:
            # Listar sesiones del usuario para verificar si existe
            sessions: List[Session] = await self.list_sessions(user_id)

            for session in sessions:
                # Session es un objeto con atributo 'id', no un dict
                sess_id = session.id if hasattr(session, 'id') else None
                if sess_id == session_id:
                    logger.info(f"Sesión encontrada: {session_id}")
                    return session

            logger.warning(f"Sesión {session_id} no encontrada para user_id {user_id}")
            return None

        except Exception as e:
            logger.error(f"Error obteniendo sesión {session_id}: {e}", exc_info=True)
            raise

    async def list_sessions(self, user_id: str) -> List[Session]:
        """
        Lista todas las sesiones de un usuario

        Args:
            user_id: Identificador del usuario

        Returns:
            Lista de objetos Session del usuario
        """
        try:
            sessions_response: ListSessionsResponse = await self.session_service.list_sessions(
                app_name=self.app_name,
                user_id=user_id
            )

            # ListSessionsResponse tiene un atributo 'sessions' que es una lista
            sessions_list: List[Session] = sessions_response.sessions if hasattr(sessions_response, 'sessions') else []

            logger.info(f"Encontradas {len(sessions_list)} sesiones para user_id: {user_id}")
            return sessions_list

        except Exception as e:
            logger.error(f"Error listando sesiones para user_id {user_id}: {e}", exc_info=True)
            return []

    async def delete_session(self, user_id: str, session_id: str) -> bool:
        """
        Elimina una sesión específica

        Args:
            user_id: Identificador del usuario
            session_id: ID de la sesión a eliminar

        Returns:
            True si se eliminó exitosamente, False en caso contrario
        """
        try:
            logger.info(f"Eliminando sesión {session_id} para user_id: {user_id}")

            await self.session_service.delete_session(
                app_name=self.app_name,
                user_id=user_id,
                session_id=session_id
            )

            logger.info(f"Sesión {session_id} eliminada exitosamente")
            return True

        except Exception as e:
            logger.error(f"Error eliminando sesión {session_id}: {e}")
            return False

    async def get_or_create_session(
        self,
        user_id: str,
        initial_state: Optional[Dict[str, Any]] = None
    ) -> tuple[str, Session]:
        """
        Obtiene la sesión más reciente del usuario o crea una nueva si no existe

        Args:
            user_id: Identificador del usuario
            initial_state: Estado inicial si se necesita crear una nueva sesión

        Returns:
            Dict con información de la sesión
        """
        try:
            # Intentar obtener sesiones existentes
            sessions: List[Session] = await self.list_sessions(user_id)

            if sessions and len(sessions) > 0:
                # Retornar la sesión más reciente
                most_recent: Session = sessions[0]
                logger.info(f"Usando sesión existente: {most_recent.get('id', 'unknown')}")
                return (user_id, most_recent)

            # Si no hay sesiones, crear una nueva
            logger.info(f"No se encontraron sesiones existentes, creando nueva para user_id: {user_id}")
            return await self.create_session(user_id, initial_state)

        except Exception as e:
            logger.error(f"Error en get_or_create_session para user_id {user_id}: {e}")
            raise

    async def update_session_state(
        self,
        user_id: str,
        session_id: str,
        state_delta: Dict[str, Any]
    ) -> bool:
        """
        Actualiza el estado de una sesión usando state_delta

        Nota: La actualización de estado se maneja automáticamente por Agent Engine
        cuando se usa state_delta en stream_query. Este método es auxiliar.

        Args:
            user_id: Identificador del usuario
            session_id: ID de la sesión
            state_delta: Cambios incrementales al estado

        Returns:
            True si se actualizó exitosamente
        """
        try:
            logger.info(f"Actualizando estado de sesión {session_id} con delta: {state_delta.keys()}")
            # El estado se actualiza automáticamente en stream_query con state_delta
            # Este método es principalmente para logging y validación
            return True

        except Exception as e:
            logger.error(f"Error actualizando estado de sesión {session_id}: {e}")
            return False
