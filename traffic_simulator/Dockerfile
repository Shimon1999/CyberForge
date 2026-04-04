FROM python:3.11-slim
WORKDIR /sim
COPY main.py .
RUN pip install --no-cache-dir httpx
CMD ["python", "main.py"]
