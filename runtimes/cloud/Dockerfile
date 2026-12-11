FROM python:3.12-slim

WORKDIR /app

# Servidor em nuvem: somente biblioteca padrao, sem dependencias.
COPY runtimes/cloud/mcp_server_cloud.py /app/mcp_server_cloud.py

RUN mkdir -p /data/workspace \
    && useradd -m mauxsi \
    && chown -R mauxsi:mauxsi /app /data/workspace

USER mauxsi

ENV PORT=3000 \
    MAUXSI_CLOUD_ROOT=/data/workspace \
    MAUXSI_CLOUD_ALLOW_WRITES=0 \
    MAUXSI_CLOUD_RATE_PER_MINUTE=60

EXPOSE 3000

CMD ["python3", "mcp_server_cloud.py"]
