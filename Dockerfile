FROM python:3.12-slim

WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ .

ENV DB_PATH=/data/messages.db
VOLUME /data
EXPOSE 8042

CMD ["gunicorn", "--bind", "0.0.0.0:8042", "--workers", "2", "app:app"]
