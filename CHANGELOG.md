# Changelog

## 1.1.0

- Isolate IoC state per FastAPI application instead of process-wide singletons.
- Drive startup and shutdown through the ASGI lifespan so custom app lifespans still run Hive hooks.
- Scan foundation package trees for beans, matching endpoint discovery.
- Reuse foundation and endpoint hook instances across configure, startup, and shutdown.
- Resolve package directories with absolute paths and skip folders that are not packages.
- Treat primitive hook parameters with defaults as ordinary values, not beans.
- Make the `X-Process-Time` header opt-in through `enable_process_time_header`.
- Publish a typed public API from `fastapi_hive` and package metadata from `pyproject.toml`.
- Support Python 3.10 through 3.14.
