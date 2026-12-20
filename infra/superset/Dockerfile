FROM apache/superset:4.1.2
USER root
RUN --mount=type=bind,source=infra/wheels,target=/wheels if ls /wheels/psycopg2_binary-2.9.10-*.whl >/dev/null 2>&1; then pip install --no-index --find-links=/wheels psycopg2-binary==2.9.10; else pip install --timeout 90 --no-cache-dir psycopg2-binary==2.9.10; fi
COPY infra/superset /app/stockvision
USER superset
CMD ["sh", "/app/stockvision/start.sh"]

