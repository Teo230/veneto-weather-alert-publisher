FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/src
RUN groupadd -g 10001 publisher && useradd -u 10001 -g publisher -M publisher
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ src/
COPY templates/ templates/
RUN mkdir -p /app/data && chown -R publisher:publisher /app/data
USER publisher
ENTRYPOINT ["python", "-m", "weather_alert_publisher"]

