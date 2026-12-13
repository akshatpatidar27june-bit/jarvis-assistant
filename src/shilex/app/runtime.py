"""Runs the core on its own thread + event loop, separate from the UI thread."""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import threading
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

from shilex.app.background import BackgroundServices
from shilex.app.bootstrap import build_core
from shilex.app.core import Core, CoreOptions
from shilex.app.gateway import CommandGateway
from shilex.app.hand_gestures import HandGestures
from shilex.app.remote_service import RemoteService
from shilex.core.events import Event
from shilex.vision.gestures import Pose

log = logging.getLogger(__name__)

T = TypeVar("T")
# Generous: macOS keychain prompts block startup until the user answers them.
STARTUP_TIMEOUT_S = 300.0
SHUTDOWN_TIMEOUT_S = 8.0


class RuntimeStoppedError(RuntimeError):
    """Raised when a command is submitted after shutdown began."""


class CoreRuntime:
    def __init__(self, options: CoreOptions) -> None:
        self._options = options
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._startup_error: BaseException | None = None
        self._shutdown: asyncio.Event | None = None
        self.core: Core | None = None
        self.gateway: CommandGateway | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._thread_main, name="shilex-core", daemon=True)
        self._thread.start()
        if not self._ready.wait(STARTUP_TIMEOUT_S):
            raise RuntimeError("core did not start in time")
        if self._startup_error is not None:
            raise RuntimeError("core failed to start") from self._startup_error

    def submit(
        self, factory: Callable[[CommandGateway], Coroutine[Any, Any, T]]
    ) -> concurrent.futures.Future[T]:
        """Schedule ``factory(gateway)`` on the core loop from any thread."""
        if not self.running or self._loop is None or self.gateway is None:
            raise RuntimeStoppedError("core runtime is not running")
        return asyncio.run_coroutine_threadsafe(factory(self.gateway), self._loop)

    @property
    def running(self) -> bool:
        loop = self._loop
        return (
            loop is not None
            and not loop.is_closed()
            and self._shutdown is not None
            and not self._shutdown.is_set()
        )

    def subscribe(self, handler: Callable[[Event], None]) -> None:
        """Handler runs on the core thread; it must hand off quickly."""
        assert self.core is not None
        self.core.bus.subscribe(handler)

    def stop(self) -> None:
        loop, shutdown = self._loop, self._shutdown
        if loop is None or shutdown is None or loop.is_closed():
            return
        loop.call_soon_threadsafe(shutdown.set)
        if self._thread is not None:
            self._thread.join(SHUTDOWN_TIMEOUT_S)
            if self._thread.is_alive():
                log.error("core thread did not stop in time")

    # -- core thread ------------------------------------------------------------

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._main())
        except BaseException as exc:
            log.exception("core crashed")
            self._startup_error = self._startup_error or exc
            self._ready.set()
        finally:
            loop.run_until_complete(loop.shutdown_asyncgens())
            loop.close()

    async def _main(self) -> None:
        self._shutdown = asyncio.Event()
        try:
            core = await build_core(self._options)
        except BaseException as exc:
            self._startup_error = exc
            self._ready.set()
            raise
        self.core = core
        core.utilities.start()
        self.gateway = CommandGateway(core)
        background = BackgroundServices(core)
        background.start()
        remote = RemoteService(core, self.gateway)
        self.gateway.remote = remote
        gateway = self.gateway
        gestures = HandGestures(
            core.bus,
            self._options.paths.cache_dir,
            {Pose.OPEN_PALM: gateway.interrupt, Pose.PINCH: gateway.toggle_listening},
        )
        gateway.gestures = gestures
        await remote.apply_settings()
        self._ready.set()
        log.info("core ready")
        await self._shutdown.wait()
        log.info("core shutting down")
        await remote.stop()
        await gestures.stop()
        await self._teardown(core, background)

    async def _teardown(self, core: Core, background: BackgroundServices) -> None:
        core.utilities.stop()
        core.confirmations.cancel_all("app closing")
        await core.live_screen.stop()
        core.executor.cancel_background()
        if core.voice is not None:
            await core.voice.close()
        await core.supervisor.stop("App closing")
        await core.whatsapp.close()
        await background.stop()
        if core.speaker is not None:
            core.speaker.stop()
        await asyncio.to_thread(core.db.close)
