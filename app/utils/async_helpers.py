"""
Async Helpers
=============

Utilidades para manejo de event loops en entorno híbrido Flask + Gevent + AsyncIO.

Este módulo proporciona funciones helper para manejar event loops de forma segura
cuando se trabaja con Flask síncrono, Gevent workers, y código asyncio.

Context:
--------
- Flask es un framework síncrono (WSGI)
- Gunicorn con workers Gevent proporciona concurrencia con greenlets
- El código de negocio usa asyncio (async/await)
- nest_asyncio permite event loops anidados

Problema que resuelve:
---------------------
Después de un tiempo, los event loops de Gevent se cierran y no se pueden
reutilizar, causando "RuntimeError: Event loop is closed". Este módulo
detecta loops cerrados y crea nuevos automáticamente.

Usage:
------
    from utils.async_helpers import get_or_create_event_loop

    # En cualquier endpoint
    loop = get_or_create_event_loop()
    result = loop.run_until_complete(some_async_function())
"""

import asyncio
import logging
from typing import Optional
from core import get_logger

logger: logging.Logger = get_logger(__name__)


def get_or_create_event_loop() -> asyncio.AbstractEventLoop:
    """
    Obtiene el event loop actual o crea uno nuevo si está cerrado.

    Esta función es esencial para trabajar con Flask + Gevent + AsyncIO:
    - Intenta obtener el event loop actual
    - Si está cerrado, crea uno nuevo
    - Si no existe, crea uno nuevo
    - Configura el nuevo loop como el loop actual del thread

    Returns:
        asyncio.AbstractEventLoop: Event loop listo para usar

    Example:
        >>> loop = get_or_create_event_loop()
        >>> result = loop.run_until_complete(async_function())

    Notes:
        - Esta función es thread-safe para el contexto de Gevent
        - Los nuevos loops se crean cuando los anteriores se cierran
        - nest_asyncio debe estar aplicado en el módulo que llama
        - Los logs DEBUG mostrarán cuando se crean nuevos loops
    """
    try:
        loop: asyncio.AbstractEventLoop = asyncio.get_event_loop()

        # Verificar si el loop está cerrado
        if loop.is_closed():
            logger.debug("Event loop is closed, creating new one")
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            logger.info("Created new event loop (previous was closed)")

        return loop

    except RuntimeError as e:
        # No hay event loop en este thread
        logger.debug(f"No event loop exists ({e}), creating new one")
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        logger.info("Created new event loop (no loop existed)")
        return loop


def ensure_event_loop_running() -> bool:
    """
    Verifica que el event loop actual esté corriendo y disponible.

    Returns:
        bool: True si hay un loop válido disponible, False otherwise

    Example:
        >>> if ensure_event_loop_running():
        ...     # Safe to use loop
        ...     pass
    """
    try:
        loop: asyncio.AbstractEventLoop = asyncio.get_event_loop()
        return loop is not None and not loop.is_closed()
    except RuntimeError:
        return False


def get_event_loop_info() -> dict:
    """
    Obtiene información de diagnóstico sobre el event loop actual.

    Útil para debugging y monitoring del estado de los event loops.

    Returns:
        dict: Información sobre el event loop actual

    Example:
        >>> info = get_event_loop_info()
        >>> print(f"Loop running: {info['is_running']}")
    """
    try:
        loop: asyncio.AbstractEventLoop = asyncio.get_event_loop()

        return {
            "exists": True,
            "is_running": loop.is_running(),
            "is_closed": loop.is_closed(),
            "loop_type": type(loop).__name__,
            "debug_mode": loop.get_debug(),
        }

    except RuntimeError as e:
        return {
            "exists": False,
            "error": str(e),
            "is_running": False,
            "is_closed": True,
            "loop_type": None,
            "debug_mode": None,
        }


def run_async_safely(coro, timeout: Optional[float] = None):
    """
    Ejecuta una coroutine de forma segura, manejando event loops cerrados.

    Esta es una función conveniente que combina get_or_create_event_loop()
    con run_until_complete() en una sola llamada.

    Args:
        coro: Coroutine a ejecutar
        timeout: Timeout opcional en segundos

    Returns:
        El resultado de la coroutine

    Raises:
        asyncio.TimeoutError: Si se excede el timeout
        Exception: Cualquier excepción lanzada por la coroutine

    Example:
        >>> result = run_async_safely(my_async_function())
        >>> result = run_async_safely(my_async_function(), timeout=30.0)
    """
    loop = get_or_create_event_loop()

    if timeout:
        # Envolver en asyncio.wait_for para timeout
        async def with_timeout():
            return await asyncio.wait_for(coro, timeout=timeout)

        return loop.run_until_complete(with_timeout())
    else:
        return loop.run_until_complete(coro)

