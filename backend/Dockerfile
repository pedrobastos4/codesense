FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 codesense
WORKDIR /srv
COPY pyproject.toml ./
# As dependências ficam em uma camada própria, refeita só quando o pyproject muda.
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > /tmp/req.txt \
    && pip install -r /tmp/req.txt

FROM base AS test
RUN pip install "pytest>=8.3" "pytest-cov>=6" "pypdf>=5" "mypy>=1.14"
COPY . .
CMD ["pytest"]

FROM base AS runtime
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
RUN mkdir -p /data && chown codesense:codesense /data
USER codesense
ENV CODESENSE_DATA_DIR=/data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
