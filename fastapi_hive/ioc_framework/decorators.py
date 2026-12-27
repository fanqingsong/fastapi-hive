import inspect
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, get_type_hints

from fastapi.params import Depends as DependsParam

from fastapi_hive.ioc_framework.beans import BeanCondition
from fastapi_hive.ioc_framework.registry import HiveKey


@dataclass
class HiveMeta:
    role: str
    name: str
    order: int = 0
    profiles: list[str] | None = None
    enabled_when: str | None = None


def _attach(cls: type, role: str, name: str, order: int, profiles, enabled_when) -> type:
    cls.__hive__ = HiveMeta(
        role=role,
        name=name,
        order=order,
        profiles=list(profiles) if profiles else None,
        enabled_when=enabled_when,
    )
    return cls


LIFECYCLE_METHODS = frozenset({
    "configure",
    "before_endpoint_startup",
    "after_endpoint_startup",
    "before_endpoint_shutdown",
    "after_endpoint_shutdown",
    "startup",
    "shutdown",
    "run",
})


def foundation(name: str, order: int = 0, profiles: Sequence[str] | None = None,
                enabled_when: str | None = None) -> Callable:
    def wrap(cls: type) -> type:
        _attach(cls, "foundation", name, order, profiles, enabled_when)
        collect_providers(cls)
        return cls

    return wrap


def endpoint(name: str, order: int = 0, profiles: Sequence[str] | None = None,
             enabled_when: str | None = None) -> Callable:
    def wrap(cls: type) -> type:
        _attach(cls, "endpoint", name, order, profiles, enabled_when)
        collect_providers(cls)
        return cls

    return wrap


def runner(name: str, order: int = 0, profiles: Sequence[str] | None = None,
           enabled_when: str | None = None) -> Callable:
    def wrap(cls: type) -> type:
        _attach(cls, "runner", name, order, profiles, enabled_when)
        collect_providers(cls)
        return cls

    return wrap


def provides(key: Any, scope: str = "app") -> Callable:
    if scope not in ("app", "request", "transient"):
        raise ValueError(f"provides scope must be 'app', 'request' or 'transient', got {scope!r}")

    def wrap(fn: Callable) -> Callable:
        fn.__hive_provides__ = key
        fn.__hive_provides_scope__ = scope
        return fn

    return wrap


class Qualifier:
    def __init__(self, name: Any):
        self.name = name


def component(
    key: Any = None, scope: str = "app", primary: bool = False, lazy: bool = False
) -> Callable:
    if scope not in ("app", "request", "transient"):
        raise ValueError(f"component scope must be 'app', 'request' or 'transient', got {scope!r}")

    def wrap(cls: type) -> type:
        cls.__hive_component__ = {
            "key": key if key is not None else cls,
            "scope": scope,
            "primary": primary,
            "lazy": lazy,
        }
        return cls

    return wrap


def autoconfigure(
    name: str,
    order: int = 0,
    after: Sequence[str] | None = None,
    before: Sequence[str] | None = None,
) -> Callable:
    def wrap(cls: type) -> type:
        existing = getattr(cls, "__hive_autoconfigure__", None) or {}
        cls.__hive_autoconfigure__ = {
            "name": name,
            "order": order,
            "after": list(after or existing.get("after") or []),
            "before": list(before or existing.get("before") or []),
            "conditions": existing.get("conditions") or getattr(cls, "__hive_conditional__", None),
        }
        collect_providers(cls)
        return cls

    return wrap


def conditional(
    on_import: str | None = None,
    on_missing: Any = None,
    on_bean: Any = None,
    enabled_when: str | None = None,
    profiles: Sequence[str] | None = None,
    on_property: str | None = None,
) -> Callable:
    condition = BeanCondition(
        on_import=on_import,
        on_missing=on_missing,
        on_bean=on_bean,
        enabled_when=enabled_when,
        profiles=list(profiles) if profiles else None,
        on_property=on_property,
    )

    def wrap(obj):
        auto = getattr(obj, "__hive_autoconfigure__", None)
        if isinstance(auto, dict):
            auto["conditions"] = condition
        obj.__hive_conditional__ = condition
        return obj

    return wrap


def _feature_enabled(features: dict, dotted: str) -> bool:
    current = features or {}
    for part in dotted.split("."):
        if not isinstance(current, dict) or part not in current:
            return False
        current = current[part]
    return bool(current)


def is_enabled(meta: HiveMeta, config) -> bool:
    if meta.profiles and not (set(meta.profiles) & set(config.ACTIVE_PROFILES or [])):
        return False
    if meta.enabled_when and not _feature_enabled(config.FEATURES or {}, meta.enabled_when):
        return False
    return True


def collect_hooks(module, *, role: str) -> list[type]:
    if module is None:
        return []

    hooks: list[type] = []
    seen = set()
    for obj in list(vars(module).values()):
        if not isinstance(obj, type) or obj in seen:
            continue
        seen.add(obj)
        hive = getattr(obj, "__hive__", None)
        if hive is None or hive.role != role:
            continue
        hooks.append(obj)
    return hooks


@dataclass
class ProviderSpec:
    name: str
    key: Any
    scope: str


def _callable_func(value: Any) -> Callable | None:
    if isinstance(value, (staticmethod, classmethod)):
        return value.__func__
    if inspect.isfunction(value) or inspect.ismethod(value):
        return value
    return None


def collect_providers(cls: type) -> list[ProviderSpec]:
    specs = {}
    for klass in reversed(cls.__mro__):
        if klass is object:
            continue
        for name, value in klass.__dict__.items():
            func = _callable_func(value)
            if func is None:
                continue
            key = getattr(func, "__hive_provides__", None)
            if name in LIFECYCLE_METHODS and key is not None:
                raise TypeError(
                    f"{cls.__name__}.{name} is a lifecycle method and cannot use @provides"
                )
            if key is None:
                specs.pop(name, None)
                continue
            specs[name] = ProviderSpec(
                name=name,
                key=key,
                scope=getattr(func, "__hive_provides_scope__", "app"),
            )
    return list(specs.values())


def _hive_key_from_default(default: Any) -> Any:
    if isinstance(default, DependsParam) and isinstance(default.dependency, HiveKey):
        return default.dependency.key
    return None


def _context_get(context, key, request=None):
    if context is None:
        raise KeyError(f"Hive dependency {key!r} is not registered")
    if hasattr(context, "definitions"):
        return context.get(key, request)
    if hasattr(context, "has") and context.has(key):
        return context.get(key)
    raise KeyError(f"Hive dependency {key!r} is not registered")


def resolve_params(func: Callable, context, request=None, extras=None) -> dict:
    extras = extras or {}
    try:
        hints = get_type_hints(func, include_extras=True)
    except Exception:
        try:
            hints = get_type_hints(func)
        except Exception:
            hints = {}
    kwargs = {}
    for name, param in inspect.signature(func).parameters.items():
        if name == "self":
            continue
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        hive_key = _hive_key_from_default(param.default)
        if hive_key is not None:
            kwargs[name] = _context_get(context, hive_key, request)
            continue
        hint = hints.get(name)
        if hint is not None and hint in extras:
            kwargs[name] = extras[hint]
            continue
        if hint is not None:
            from fastapi_hive.ioc_framework.beans import (
                is_injectable_hint,
                qualifier_from_hint,
                unwrap_hint,
            )

            if is_injectable_hint(hint):
                key = qualifier_from_hint(hint) or unwrap_hint(hint)
                if key in extras:
                    kwargs[name] = extras[key]
                    continue
                kwargs[name] = _context_get(context, key, request)
                continue
        if param.default is not inspect.Parameter.empty:
            continue
        raise TypeError(f"Cannot inject parameter {name!r} of {func.__qualname__}")
    return kwargs


def create_hook(cls: type, context, extras=None, request=None) -> Any:
    kwargs = resolve_params(cls.__init__, context, request, extras)
    return cls(**kwargs)


def select_hooks(pairs: Sequence[tuple[type, Any]], config) -> list[tuple[type, Any]]:
    chosen = [(cls, meta) for cls, meta in pairs if is_enabled(cls.__hive__, config)]
    chosen.sort(key=lambda item: (item[0].__hive__.order, item[0].__hive__.name))
    return chosen


def call_injected_sync(method: Callable, context, request=None, extras=None):
    kwargs = resolve_params(method, context, request, extras)
    if inspect.iscoroutinefunction(method):
        raise TypeError(f"{method.__qualname__} must be synchronous")
    result = method(**kwargs)
    if inspect.isawaitable(result):
        raise TypeError(f"{method.__qualname__} must be synchronous")
    return result


async def call_injected(method: Callable, context, request=None, extras=None):
    kwargs = resolve_params(method, context, request, extras)
    result = method(**kwargs)
    if inspect.isawaitable(result):
        result = await result
    return result


def invoke_sync(instance: Any, method_name: str, context, request=None, extras=None):
    method = getattr(instance, method_name)
    return call_injected_sync(method, context, request, extras)


async def invoke(instance: Any, method_name: str, context, request=None, extras=None):
    method = getattr(instance, method_name)
    return await call_injected(method, context, request, extras)


def bind_foundation(instance: Any, app, meta) -> None:
    instance.app = app
    instance.foundation = meta


def bind_endpoint(instance: Any, app, meta) -> None:
    instance.app = app
    instance.endpoint = meta


def bind_runner(instance: Any, app) -> None:
    instance.app = app
