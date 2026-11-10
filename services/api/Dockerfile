FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.9.9 && uv sync --frozen --no-dev
COPY packages ./packages
COPY services ./services
ENV PYTHONPATH=/app/packages/contracts/python:/app/services/api:/app/services/worker:/app
ENV APP_ENV=production
USER 65532:65532
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "cargopulse_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
