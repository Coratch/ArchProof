FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m pip install --no-cache-dir .

COPY alembic.ini ./
COPY alembic ./alembic
COPY examples ./examples
COPY tests/fixtures ./tests/fixtures

USER 65532:65532

CMD ["uvicorn", "archproof.bootstrap:create_configured_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
