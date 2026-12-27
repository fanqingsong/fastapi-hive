from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi_hive.ioc_framework import IoCFramework
from fastapi_hive.ioc_framework.decorators import resolve_params
from fastapi_hive.ioc_framework.registry import HiveRegistry
from fastapi_hive.ioc_framework.scan import filesystem_path_to_module
from starlette.testclient import TestClient


def _write_pkg(root: Path, package: str, body: str) -> None:
    module_dir = root / package
    module_dir.mkdir(parents=True)
    (root / "__init__.py").write_text("", encoding="utf-8")
    (module_dir / "__init__.py").write_text(body, encoding="utf-8")


def test_two_apps_do_not_share_container_state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))

    _write_pkg(
        tmp_path / "found_a",
        "alpha",
        "from fastapi_hive.ioc_framework.decorators import foundation, provides\n"
        "from fastapi_hive.ioc_framework.foundation_hooks import FoundationHooks\n"
        "\n"
        "@foundation(name='alpha')\n"
        "class Alpha(FoundationHooks):\n"
        "    @provides('token')\n"
        "    def token(self):\n"
        "        return 'a'\n",
    )
    (tmp_path / "ep_a").mkdir()
    (tmp_path / "ep_a" / "__init__.py").write_text("", encoding="utf-8")
    _write_pkg(
        tmp_path / "found_b",
        "beta",
        "from fastapi_hive.ioc_framework.decorators import foundation, provides\n"
        "from fastapi_hive.ioc_framework.foundation_hooks import FoundationHooks\n"
        "\n"
        "@foundation(name='beta')\n"
        "class Beta(FoundationHooks):\n"
        "    @provides('token')\n"
        "    def token(self):\n"
        "        return 'b'\n",
    )
    (tmp_path / "ep_b").mkdir()
    (tmp_path / "ep_b" / "__init__.py").write_text("", encoding="utf-8")

    app_a = FastAPI()
    IoCFramework.bootstrap(
        app_a,
        settings={
            "foundation_package_path": str(tmp_path / "found_a"),
            "endpoint_package_paths": [str(tmp_path / "ep_a")],
        },
    )
    app_b = FastAPI()
    IoCFramework.bootstrap(
        app_b,
        settings={
            "foundation_package_path": str(tmp_path / "found_b"),
            "endpoint_package_paths": [str(tmp_path / "ep_b")],
        },
    )

    with TestClient(app_a), TestClient(app_b):
        assert app_a.state.hive.get("token") == "a"
        assert app_b.state.hive.get("token") == "b"


def test_custom_lifespan_still_runs_hive_hooks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    events = []

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        events.append("user-start")
        yield
        events.append("user-stop")

    _write_pkg(
        tmp_path / "life_foundation",
        "life",
        "from fastapi_hive.ioc_framework.decorators import foundation\n"
        "from fastapi_hive.ioc_framework.foundation_hooks import FoundationHooks\n"
        "\n"
        "@foundation(name='life')\n"
        "class Life(FoundationHooks):\n"
        "    def before_endpoint_startup(self):\n"
        "        self.app.state.events.append('hive-start')\n"
        "    def after_endpoint_shutdown(self):\n"
        "        self.app.state.events.append('hive-stop')\n",
    )
    (tmp_path / "life_endpoints").mkdir()
    (tmp_path / "life_endpoints" / "__init__.py").write_text("", encoding="utf-8")

    app = FastAPI(lifespan=lifespan)
    app.state.events = events
    IoCFramework.bootstrap(
        app,
        settings={
            "foundation_package_path": str(tmp_path / "life_foundation"),
            "endpoint_package_paths": [str(tmp_path / "life_endpoints")],
        },
    )

    with TestClient(app):
        assert events == ["hive-start", "user-start"]
    assert events == ["hive-start", "user-start", "user-stop", "hive-stop"]


def test_foundation_submodule_beans_are_scanned(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    foundation = tmp_path / "scan_foundation" / "db"
    nested = foundation / "impl"
    nested.mkdir(parents=True)
    (tmp_path / "scan_foundation" / "__init__.py").write_text("", encoding="utf-8")
    (foundation / "__init__.py").write_text(
        "from fastapi_hive.ioc_framework.decorators import foundation\n"
        "from fastapi_hive.ioc_framework.foundation_hooks import FoundationHooks\n"
        "\n"
        "@foundation(name='db')\n"
        "class Db(FoundationHooks):\n"
        "    pass\n",
        encoding="utf-8",
    )
    (nested / "__init__.py").write_text(
        "from fastapi_hive.ioc_framework.decorators import component\n"
        "\n"
        "@component()\n"
        "class Engine:\n"
        "    pass\n",
        encoding="utf-8",
    )
    (tmp_path / "scan_endpoints").mkdir()
    (tmp_path / "scan_endpoints" / "__init__.py").write_text("", encoding="utf-8")

    app = FastAPI()
    IoCFramework.bootstrap(
        app,
        settings={
            "foundation_package_path": str(tmp_path / "scan_foundation"),
            "endpoint_package_paths": [str(tmp_path / "scan_endpoints")],
        },
    )
    from importlib import import_module

    engine_mod = import_module("scan_foundation.db.impl")
    assert app.state.hive.has(engine_mod.Engine)


def test_hook_instance_is_reused_across_lifecycle(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    _write_pkg(
        tmp_path / "reuse_foundation",
        "reuse",
        "from fastapi_hive.ioc_framework.decorators import foundation\n"
        "from fastapi_hive.ioc_framework.foundation_hooks import FoundationHooks\n"
        "\n"
        "@foundation(name='reuse')\n"
        "class Reuse(FoundationHooks):\n"
        "    def configure(self):\n"
        "        self.marker = 'configured'\n"
        "        self.app.state.hook_id = id(self)\n"
        "    def before_endpoint_startup(self):\n"
        "        self.app.state.same_hook = id(self) == self.app.state.hook_id\n"
        "        self.app.state.marker = self.marker\n",
    )
    (tmp_path / "reuse_endpoints").mkdir()
    (tmp_path / "reuse_endpoints" / "__init__.py").write_text("", encoding="utf-8")

    app = FastAPI()
    IoCFramework.bootstrap(
        app,
        settings={
            "foundation_package_path": str(tmp_path / "reuse_foundation"),
            "endpoint_package_paths": [str(tmp_path / "reuse_endpoints")],
        },
    )
    with TestClient(app):
        assert app.state.same_hook is True
        assert app.state.marker == "configured"


def test_primitive_defaults_are_not_treated_as_beans():
    def handler(limit: int = 10, name: str = "hive"):
        return limit, name

    assert resolve_params(handler, HiveRegistry()) == {}


def test_absolute_package_path_maps_to_module(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    package = tmp_path / "pkg" / "child"
    package.mkdir(parents=True)
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (package / "__init__.py").write_text("", encoding="utf-8")
    assert filesystem_path_to_module(str(package)) == "pkg.child"


def test_non_package_directories_are_skipped(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    endpoints = tmp_path / "endpoints"
    endpoints.mkdir()
    (endpoints / "__init__.py").write_text("", encoding="utf-8")
    (endpoints / "notes_data").mkdir()
    demo = endpoints / "demo"
    demo.mkdir()
    (demo / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "foundation").mkdir()
    (tmp_path / "foundation" / "__init__.py").write_text("", encoding="utf-8")

    app = FastAPI()
    hive = IoCFramework.bootstrap(
        app,
        settings={
            "foundation_package_path": str(tmp_path / "foundation"),
            "endpoint_package_paths": [str(endpoints)],
        },
    )
    names = {meta.name for meta in hive._endpoint_container.endpoints.values()}
    assert names == {"demo"}


def test_bootstrap_twice_on_same_app_fails(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "foundation").mkdir()
    (tmp_path / "endpoints").mkdir()
    app = FastAPI()
    settings = {
        "foundation_package_path": str(tmp_path / "foundation"),
        "endpoint_package_paths": [str(tmp_path / "endpoints")],
    }
    IoCFramework.bootstrap(app, settings=settings)
    with pytest.raises(RuntimeError, match="already initialized"):
        IoCFramework.bootstrap(app, settings=settings)
