FROM python:3.13-slim

ENV PYTHONNOUSERSITE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --pre -r requirements.txt
COPY main.py inventory.py api-ca.pem ./
RUN chmod 0444 api-ca.pem

EXPOSE 8088
USER 10001:10001
CMD ["python", "main.py"]
