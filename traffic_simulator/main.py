"""
CyberForge Traffic Simulator — posture traffic stream.
Runs realistic background traffic against a generated environment.
Env vars:
  TARGET_URL     — e.g. http://env-abc-app:8080
  ATTACKER_RATIO — float 0.0-1.0, reserved for future use (MVP: posture only)
  APP_TYPE       — fintech | healthcare | ecommerce
"""
import asyncio
import os
import random
import httpx

TARGET_URL = os.environ["TARGET_URL"]
APP_TYPE = os.environ.get("APP_TYPE", "fintech")

POSTURE_ROUTES: dict[str, list[tuple[str, str]]] = {
    "fintech": [
        ("GET", "/health"),
        ("POST", "/api/v1/auth/register"),
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/accounts"),
        ("GET", "/docs"),
    ],
    "healthcare": [
        ("GET", "/health"),
        ("POST", "/api/v1/auth/register"),
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/records"),
        ("GET", "/docs"),
    ],
    "ecommerce": [
        ("GET", "/health"),
        ("POST", "/api/v1/auth/register"),
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/orders"),
        ("GET", "/docs"),
    ],
}

DUMMY_USER = {"email": f"posture-{random.randint(1000,9999)}@example.com", "password": "TrafficSim#1"}


async def posture_loop() -> None:
    """Continuously send realistic background traffic."""
    routes = POSTURE_ROUTES.get(APP_TYPE, POSTURE_ROUTES["fintech"])
    token: str | None = None

    async with httpx.AsyncClient(base_url=TARGET_URL, timeout=5.0) as client:
        # Register once
        try:
            await client.post("/api/v1/auth/register", json=DUMMY_USER)
        except Exception:
            pass

        while True:
            try:
                # Refresh token periodically
                if token is None:
                    r = await client.post("/api/v1/auth/login", json=DUMMY_USER)
                    if r.status_code == 200:
                        token = r.json().get("access_token")

                method, path = random.choice(routes)
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                if method == "GET":
                    await client.get(path, headers=headers)
                await asyncio.sleep(random.uniform(1.0, 4.0))
            except Exception:
                token = None
                await asyncio.sleep(5.0)


if __name__ == "__main__":
    asyncio.run(posture_loop())
