
from loguru import logger

from fastapi_hive.ioc_framework.scan import (
    collect_root_hooks,
    filesystem_path_to_module,
    import_package_tree,
    iter_child_packages,
)


def collect_root_endpoint_hooks(imported_modules):
    return collect_root_hooks(imported_modules, role="endpoint")


class EndpointMeta:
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


class EndpointContainer:
    def __init__(self):
        self._endpoints = {}
        self._endpoint_package_paths = set()

    @property
    def endpoints(self):
        return self._endpoints

    def register_endpoint_package_paths(self, endpoint_package_paths):
        self._endpoint_package_paths = set(endpoint_package_paths)
        logger.info(
            "after registering, endpoint container_name paths = {}",
            self._endpoint_package_paths,
        )

    def load_endpoints(self):
        logger.info(
            "endpoint container_name paths = {}",
            self._endpoint_package_paths,
        )
        self._endpoints = {}

        for one_package_path in sorted(self._endpoint_package_paths):
            endpoint_paths = self._get_endpoint_paths(one_package_path)
            container_name = filesystem_path_to_module(one_package_path).rsplit(".", 1)[-1]

            for one_endpoint_name, one_endpoint_path in endpoint_paths.items():
                imported_modules = import_package_tree(one_endpoint_path)
                endpoint_instance = EndpointMeta()
                endpoint_instance.name = one_endpoint_name
                endpoint_instance.container_name = container_name
                endpoint_instance.package_path = one_package_path
                endpoint_instance.imported_module = imported_modules[0]
                endpoint_instance.imported_modules = imported_modules
                endpoint_instance.hooks = collect_root_endpoint_hooks(imported_modules)
                self._endpoints[
                    f"{container_name}.{one_endpoint_name}"
                ] = endpoint_instance

    def get_endpoint(self, endpoint_name: str):
        endpoint_name = endpoint_name.upper()
        for one_name, one_endpoint in self._endpoints.items():
            if endpoint_name == one_name.upper():
                return one_endpoint
        return None

    def _get_endpoint_paths(self, package_path) -> dict[str, str]:
        endpoint_paths = {}
        for one_name in iter_child_packages(package_path):
            endpoint_path = filesystem_path_to_module(
                f"{package_path.rstrip('/').rstrip(chr(92))}/{one_name}"
            )
            logger.info("endpoint path = {}", endpoint_path)
            endpoint_paths[one_name] = endpoint_path
        return endpoint_paths
