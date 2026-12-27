import os
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from loguru import logger
from starlette.requests import Request

from fastapi_hive.ioc_framework.application_runner import (
    ApplicationRunnerCaller,
    collect_runner_classes,
)
from fastapi_hive.ioc_framework.autoconfigure import build_definitions, scanned_modules
from fastapi_hive.ioc_framework.context import HiveContext
from fastapi_hive.ioc_framework.decorators import invoke_sync
from fastapi_hive.ioc_framework.endpoint_container import EndpointContainer
from fastapi_hive.ioc_framework.endpoint_hooks import EndpointHookCaller
from fastapi_hive.ioc_framework.foundation_container import FoundationContainer
from fastapi_hive.ioc_framework.foundation_hooks import FoundationHookCaller
from fastapi_hive.ioc_framework.hive_settings import (
    apply_hive_settings,
    dump_config,
)
from fastapi_hive.ioc_framework.ioc_config import IoCConfig
from fastapi_hive.ioc_framework.registry import HiveRegistry


class IoCFramework:
    def __init__(
        self,
        app: FastAPI,
        settings: IoCConfig | dict[str, Any] | None = None,
    ):
        self._app = app
        self._ioc_config = IoCConfig()
        overrides = (
            dump_config(settings) if isinstance(settings, IoCConfig) else settings
        )
        apply_hive_settings(
            self._ioc_config,
            overrides=overrides,
        )

        self._endpoint_container = EndpointContainer()
        self._foundation_container = FoundationContainer()
        self._foundation_hook_caller = FoundationHookCaller(
            app, self._foundation_container, self._ioc_config
        )
        self._endpoint_hook_caller = EndpointHookCaller(
            app, self._endpoint_container, self._ioc_config
        )
        self._runner_caller = ApplicationRunnerCaller(app, [], self._ioc_config)

    @classmethod
    def bootstrap(
        cls,
        app: FastAPI,
        settings: IoCConfig | dict[str, Any] | None = None,
    ) -> "IoCFramework":
        hive = cls(app, settings=settings)
        hive.init_modules()
        return hive

    @property
    def config(self):
        return self._ioc_config

    def init_modules(self) -> None:
        if getattr(self._app.state, "hive_initialized", False):
            raise RuntimeError("IoCFramework is already initialized for this app")

        self._load_foundations()
        self._load_endpoints()

        self._app.state.foundations = self._get_initial_foundation_state()
        self._app.state.endpoints = self._get_initial_endpoint_state()
        context = HiveContext(self._app)
        modules = scanned_modules(
            self._foundation_container, self._endpoint_container
        )
        definitions, autos = build_definitions(modules, self._ioc_config)
        context.add_definitions(definitions)
        context.autoconfigure_classes = autos
        context.validate()
        self._app.state.hive = context
        self._runner_caller = ApplicationRunnerCaller(
            self._app,
            collect_runner_classes(modules, self._ioc_config),
            self._ioc_config,
        )

        # Starlette requires middleware to be registered before the application
        # starts. Foundation configure() and autoconfigure.configure() install
        # shared middleware while the app is being assembled.
        self._foundation_hook_caller.run_configure()
        extras = {FastAPI: self._app}
        owners = {item.owner_cls for item in definitions}
        for cls in autos:
            if cls not in owners or not hasattr(cls, "configure"):
                continue
            instance = context.owner(cls, extras)
            invoke_sync(instance, "configure", context, extras=extras)
        context.refresh()

        self._install_lifespan()
        self._add_http_middleware()
        self._app.state.hive_initialized = True
        self._app.state.hive_framework = self

    def _get_initial_foundation_state(self):
        foundations = self._foundation_container.foundations

        state = defaultdict(dict)
        for pkg_path, foundation in foundations.items():
            state[pkg_path] = {}
            state[pkg_path]["__foundation__"] = foundation

        return state

    def _get_initial_endpoint_state(self):
        endpoints = self._endpoint_container.endpoints

        state = defaultdict(dict)
        for pkg_path, endpoint in endpoints.items():
            state[pkg_path] = {}
            state[pkg_path]["__endpoint__"] = endpoint

        return state

    def _add_http_middleware(self):
        app = self._app
        enable_timing = bool(self._ioc_config.ENABLE_PROCESS_TIME_HEADER)

        @app.middleware("http")
        async def hive_request_middleware(request: Request, call_next):
            start_time = time.perf_counter()

            request.state.foundations = self._get_initial_foundation_state()
            request.state.hive = HiveRegistry()

            response = await call_next(request)

            if enable_timing:
                process_time = time.perf_counter() - start_time
                response.headers["X-Process-Time"] = str(process_time)
                logger.debug("process_time = {}", process_time)

            return response

    def _load_foundations(self):
        logger.info("loading all foundations...")

        package_path = self._ioc_config.FOUNDATION_PACKAGE_PATH
        if not package_path or not os.path.isdir(package_path):
            logger.info("no foundation package directory, skip loading.")
            return

        self._foundation_container.register_foundation_package_path(package_path)
        self._foundation_container.load_foundations()

    def _load_endpoints(self):
        logger.info("loading all endpoints...")

        package_paths = [
            path for path in self._ioc_config.ENDPOINT_PACKAGE_PATHS
            if path and os.path.isdir(path)
        ]
        if not package_paths:
            logger.info("no endpoint package directory, skip loading.")
            return

        self._endpoint_container.register_endpoint_package_paths(package_paths)
        self._endpoint_container.load_endpoints()

    def _install_lifespan(self):
        logger.info("installing hive lifespan handlers...")
        original = self._app.router.lifespan_context

        @asynccontextmanager
        async def hive_lifespan(app: FastAPI):
            await self._run_startup()
            try:
                async with original(app) as maybe_state:
                    yield maybe_state
            finally:
                await self._run_shutdown()

        self._app.router.lifespan_context = hive_lifespan

    async def _run_startup(self) -> None:
        logger.info("running startup handlers...")
        await self._foundation_hook_caller.run_before_startup_hook()
        await self._endpoint_hook_caller.run_startup_hook()
        await self._foundation_hook_caller.run_after_startup_hook()
        await self._runner_caller.run_all()

    async def _run_shutdown(self) -> None:
        logger.info("running shutdown handlers...")
        await self._foundation_hook_caller.run_before_shutdown_hook()
        await self._endpoint_hook_caller.run_shutdown_hook()
        await self._foundation_hook_caller.run_after_shutdown_hook()
