
from loguru import logger

from fastapi_hive.ioc_framework.scan import (
    collect_root_hooks,
    filesystem_path_to_module,
    import_package_tree,
    iter_child_packages,
)


class FoundationMeta:
    def __init__(self):
        self._name: str | None = None
        self._container_name: str | None = None
        self._package_path: str | None = None
        self._imported_module = None
        self.imported_modules = []
        self.hooks = []

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str):
        self._name = value

    @property
    def container_name(self) -> str:
        return self._container_name

    @container_name.setter
    def container_name(self, value: str):
        self._container_name = value

    @property
    def package_path(self) -> str:
        return self._package_path

    @package_path.setter
    def package_path(self, value: str):
        self._package_path = value

    @property
    def imported_module(self):
        return self._imported_module

    @imported_module.setter
    def imported_module(self, value):
        self._imported_module = value


class FoundationContainer:
    def __init__(self):
        self._foundations = {}
        self._foundation_package_path = None

    @property
    def foundations(self):
        return self._foundations

    def register_foundation_package_path(self, foundation_package_path):
        self._foundation_package_path = foundation_package_path
        logger.info(
            "after registering, foundation container_name path = {}",
            self._foundation_package_path,
        )

    def load_foundations(self):
        foundation_package_path: str = self._foundation_package_path
        logger.info("foundation container_name path = {}", foundation_package_path)

        self._foundations = {}
        foundation_paths = self._get_foundation_paths(foundation_package_path)
        container_name = filesystem_path_to_module(foundation_package_path).rsplit(".", 1)[-1]

        for one_foundation_name, one_foundation_pkg_path in foundation_paths.items():
            imported_modules = import_package_tree(one_foundation_pkg_path)
            foundation_instance = FoundationMeta()
            foundation_instance.name = one_foundation_name
            foundation_instance.container_name = container_name
            foundation_instance.package_path = one_foundation_pkg_path
            foundation_instance.imported_module = imported_modules[0]
            foundation_instance.imported_modules = imported_modules
            foundation_instance.hooks = collect_root_hooks(
                imported_modules,
                role="foundation",
            )
            self._foundations[
                f"{container_name}.{one_foundation_name}"
            ] = foundation_instance

    def get_foundation(self, module_name: str):
        module_name = module_name.upper()
        for one_name, one_foundation in self._foundations.items():
            if module_name == one_name.upper():
                return one_foundation
        return None

    def _get_foundation_paths(self, package_path) -> dict[str, str]:
        foundation_paths = {}
        for one_foundation_name in iter_child_packages(package_path):
            foundation_path = filesystem_path_to_module(
                f"{package_path.rstrip('/').rstrip(chr(92))}/{one_foundation_name}"
            )
            logger.info("foundation path = {}", foundation_path)
            foundation_paths[one_foundation_name] = foundation_path
        return foundation_paths
