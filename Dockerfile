FROM python:3.12-slim

WORKDIR /app
COPY plugin.json mcp_config.json server.py metrics.py overlay_launcher.py dashboard.html ./

ENV PYTHONUNBUFFERED=1

USER nobody

ENTRYPOINT ["python3", "/app/server.py", "--data-dir=/tmp/context-monitor"]
