DOCKERFILE_CONTENT = """\
FROM python:3.11-slim
WORKDIR /srv
COPY app/ app/
RUN touch app/__init__.py && pip install --no-cache-dir fastapi uvicorn[standard] sqlalchemy aiosqlite "passlib[bcrypt]==1.7.4" "bcrypt==4.0.1" PyJWT httpx
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
"""
