clean:
	find fastapi_hive tests example -name '*.py[cod]' -delete
	find fastapi_hive tests example -name '__pycache__' -delete

install:
	python -m pip install -e ".[dev,example]"

run-example:
	python -m pip install -e ".[example]"
	test -f example/.env || cp example/.env.example example/.env
	uvicorn example.main:app --reload

test:
	pytest --cov=fastapi_hive --cov-report=term-missing

check:
	ruff check fastapi_hive tests example

docs:
	mkdocs serve
