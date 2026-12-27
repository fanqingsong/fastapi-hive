from dependency_injector import containers, providers

from fastapi_hive.ioc_framework.endpoint_container import EndpointContainer
from fastapi_hive.ioc_framework.foundation_container import FoundationContainer
from fastapi_hive.ioc_framework.ioc_config import IoCConfig


class DIContainer(containers.DeclarativeContainer):
    """Factory container kept for import compatibility.

    Runtime bootstrap constructs isolated config and module containers per
    application so two FastAPI apps in one process cannot share state.
    """

    config = providers.Configuration()

    foundation_container = providers.Factory(FoundationContainer)

    endpoint_container = providers.Factory(EndpointContainer)

    ioc_config = providers.Factory(IoCConfig)
