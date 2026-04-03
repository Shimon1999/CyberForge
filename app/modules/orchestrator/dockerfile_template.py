DOCKERFILE_CONTENT = """\
FROM python:3.11-slim
WORKDIR /app
COPY app/ .
RUN pip install --no-cache-dir fastapi uvicorn[standard] sqlalchemy aiosqlite passlib[bcrypt] PyJWT httpx
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
"""
