from fastapi import FastAPI
from loguru import logger

from fastapi_hive.ioc_framework.decorators import (
    bind_endpoint,
    create_hook,
    invoke,
    select_hooks,
)
from fastapi_hive.ioc_framework.endpoint_container import EndpointContainer, EndpointMeta
from fastapi_hive.ioc_framework.ioc_config import IoCConfig


class EndpointHooks:
    """Base class for endpoint hooks.

    Define a subclass in the endpoint package root `__init__.py` and
    decorate it with `@endpoint`. Mount the `APIRouter` from `startup`.
    """

    def __init__(self) -> None:
        self._app: FastAPI | None = None
        self._endpoint: EndpointMeta | None = None

    @property
    def app(self):
        return self._app

    @app.setter
    def app(self, value: FastAPI):
        self._app = value

    @property
    def endpoint(self):
        return self._endpoint

    @endpoint.setter
    def endpoint(self, value: EndpointMeta):
        self._endpoint = value

    def startup(self):
        pass

    def shutdown(self):
        pass


class EndpointHookCaller:
    def __init__(
        self,
        app: FastAPI,
        endpoint_container: EndpointContainer,
        ioc_config: IoCConfig,
    ):
        logger.info("endpoint hook caller is initializing.")
        self._app = app
        self._endpoint_container = endpoint_container
        self._ioc_config = ioc_config
        self._instances = {}

    def _pairs(self):
        pairs = []
        for meta in self._endpoint_container.endpoints.values():
            for cls in meta.hooks:
                pairs.append((cls, meta))
        return select_hooks(pairs, self._ioc_config)

    def _bind(self, cls, meta):
        key = (cls, meta.container_name, meta.name)
        context = getattr(self._app.state, "hive", None)
        extras = {FastAPI: self._app, EndpointMeta: meta}
        instance = self._instances.get(key)
        if instance is None:
            instance = create_hook(cls, context, extras)
            bind_endpoint(instance, self._app, meta)
            self._instances[key] = instance
        return instance, context, extras

    async def _run(self, method_name: str):
        for cls, meta in self._pairs():
            instance, context, extras = self._bind(cls, meta)
            await invoke(instance, method_name, context, extras=extras)

    async def run_startup_hook(self):
        await self._run("startup")

    async def run_shutdown_hook(self):
        await self._run("shutdown")
