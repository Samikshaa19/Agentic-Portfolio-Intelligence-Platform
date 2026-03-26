FROM python:3.11-slim

WORKDIR /app

RUN apt-get update \
 && apt-get install -y curl \
 && curl -sSL https://install.python-poetry.org | python3 - \
 && ln -s /root/.local/bin/poetry /usr/local/bin/poetry \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml poetry.lock ./

RUN poetry config virtualenvs.create false \
 && poetry install --no-interaction --no-ansi --no-root

RUN playwright install chromium --with-deps

COPY app ./app
COPY agents ./agents
COPY mcp ./mcp
COPY exercises ./exercises
COPY observability ./observability

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]