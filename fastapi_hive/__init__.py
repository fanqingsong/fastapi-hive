"""FastAPI Hive: capability-oriented FastAPI applications with IoC."""

from fastapi_hive.ioc_framework import (
    ApplicationRunner,
    HiveContext,
    HiveRegistry,
    Inject,
    IoCFramework,
    Qualifier,
    autoconfigure,
    component,
    conditional,
    endpoint,
    foundation,
    provides,
    runner,
)

__version__ = "1.1.0"

__all__ = [
    "IoCFramework",
    "foundation",
    "endpoint",
    "runner",
    "provides",
    "component",
    "autoconfigure",
    "conditional",
    "Qualifier",
    "Inject",
    "HiveRegistry",
    "HiveContext",
    "ApplicationRunner",
    "__version__",
]
