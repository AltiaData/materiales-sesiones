FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 \
    PYTHONPATH=/app/demo_unity_gateway
WORKDIR /app
COPY demo_unity_gateway/requirements.txt /tmp/demo-requirements.txt
COPY services/booking-mcp/requirements.txt /tmp/proxy-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/demo-requirements.txt -r /tmp/proxy-requirements.txt \
    && python -m pip check \
    && groupadd --gid 10001 mcp && useradd --uid 10001 --gid 10001 --no-create-home mcp
COPY demo_unity_gateway/*.py /app/demo_unity_gateway/
COPY services/booking-mcp/backend.py services/booking-mcp/proxy.py /app/
USER 10001:10001
EXPOSE 8080
CMD ["python", "/app/backend.py"]
