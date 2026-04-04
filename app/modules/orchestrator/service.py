import asyncio
import logging
import shutil
import uuid
import zipfile
from pathlib import Path

import docker
import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.environment import Environment

TEMP_DIR = Path("tmp")
logger = logging.getLogger(__name__)


class OrchestratorService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._docker = docker.from_env()

    async def deploy(self, env_id: uuid.UUID, traffic_simulator: bool = True) -> None:
        """COMPLETED → BUILDING → STARTING → READY (or ERROR)."""
        env = await self._db.get(Environment, env_id)
        if env is None or env.status != "COMPLETED":
            return

        try:
            env.status = "BUILDING"
            await self._db.commit()
            logger.info("[deploy] %s — building image", env_id)

            image_tag = await self._build_image(env_id, env.source_bundle_path)
            logger.info("[deploy] %s — image built: %s", env_id, image_tag)

            env.status = "STARTING"
            await self._db.commit()

            await self._start_container(env_id, image_tag)
            logger.info("[deploy] %s — container started", env_id)

            if traffic_simulator:
                net_name = f"env-{env_id}-net"
                await self._start_traffic_simulator(env_id, env.app_type, net_name)
                logger.info("[deploy] %s — traffic simulator started", env_id)

            target_url = f"http://env-{env_id}.{settings.base_domain}"
            internal_url = f"http://env-{env_id}-app:8080"
            logger.info("[deploy] %s — health checking %s", env_id, internal_url)
            healthy = await self._health_check(env_id, internal_url)
            if not healthy:
                raise RuntimeError("Health check timed out after 60s")

            from datetime import datetime, timedelta, timezone
            env.status = "READY"
            env.target_url = target_url
            env.ttl_expires_at = datetime.now(timezone.utc) + timedelta(minutes=env.ttl_minutes)
            await self._db.commit()
            logger.info("[deploy] %s — READY at %s", env_id, target_url)

        except Exception as exc:
            logger.exception("[deploy] %s — FAILED: %s", env_id, exc)
            env.status = "ERROR"
            env.error_message = str(exc)
            await self._db.commit()
            await self.teardown(env_id)

        finally:
            temp = TEMP_DIR / str(env_id)
            if temp.exists():
                shutil.rmtree(temp, ignore_errors=True)

    async def teardown(self, env_id: uuid.UUID) -> None:
        """Any status → EXPIRED. Stops/removes container + image + network. Never raises."""
        loop = asyncio.get_running_loop()
        container_name = f"env-{env_id}-app"
        image_tag = f"env-{env_id}-img"
        net_name = f"env-{env_id}-net"

        try:
            container = await loop.run_in_executor(
                None, lambda: self._docker.containers.get(container_name)
            )
            await loop.run_in_executor(None, lambda: container.stop(timeout=5))
            await loop.run_in_executor(None, lambda: container.remove(force=True))
        except docker.errors.NotFound:
            pass

        # Also stop traffic simulator if running
        traffic_name = f"env-{env_id}-traffic"
        try:
            traffic = await loop.run_in_executor(
                None, lambda: self._docker.containers.get(traffic_name)
            )
            await loop.run_in_executor(None, lambda: traffic.stop(timeout=3))
            await loop.run_in_executor(None, lambda: traffic.remove(force=True))
        except docker.errors.NotFound:
            pass

        try:
            await loop.run_in_executor(
                None, lambda: self._docker.images.remove(image_tag, force=True)
            )
        except docker.errors.ImageNotFound:
            pass

        try:
            net = await loop.run_in_executor(
                None, lambda: self._docker.networks.get(net_name)
            )
            await loop.run_in_executor(None, lambda: net.remove())
        except docker.errors.NotFound:
            pass

        temp = TEMP_DIR / str(env_id)
        if temp.exists():
            shutil.rmtree(temp, ignore_errors=True)

        env = await self._db.get(Environment, env_id)
        if env is not None:
            env.status = "EXPIRED"
            env.target_url = None
            await self._db.commit()

    async def _build_image(self, env_id: uuid.UUID, bundle_path: str) -> str:
        """Unzip bundle, write Dockerfile, docker build. Returns image tag."""
        from app.modules.orchestrator.dockerfile_template import DOCKERFILE_CONTENT

        temp_dir = TEMP_DIR / str(env_id)
        temp_dir.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(bundle_path) as zf:
            zf.extractall(temp_dir)

        (temp_dir / "Dockerfile").write_text(DOCKERFILE_CONTENT)

        image_tag = f"env-{env_id}-img"
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: self._docker.images.build(path=str(temp_dir), tag=image_tag, rm=True),
        )
        return image_tag

    async def _start_container(self, env_id: uuid.UUID, image_tag: str) -> str:
        """Create network + start app container with Traefik labels. Returns container id."""
        safe_id = str(env_id).replace("-", "_")
        net_name = f"env-{env_id}-net"
        container_name = f"env-{env_id}-app"

        loop = asyncio.get_running_loop()

        await loop.run_in_executor(
            None, lambda: self._docker.networks.create(net_name, driver="bridge")
        )

        labels = {
            "traefik.enable": "true",
            f"traefik.http.routers.{safe_id}.rule": f"Host(`env-{env_id}.{settings.base_domain}`)",
            f"traefik.http.routers.{safe_id}.entrypoints": "web",
            f"traefik.http.services.{safe_id}.loadbalancer.server.port": "8080",
        }

        # Start on traefik-public so Traefik routes to the correct IP
        container = await loop.run_in_executor(
            None,
            lambda: self._docker.containers.run(
                image_tag,
                name=container_name,
                network=settings.traefik_network,
                labels=labels,
                detach=True,
            ),
        )

        # Also connect to isolated env network
        env_net = await loop.run_in_executor(
            None, lambda: self._docker.networks.get(net_name)
        )
        await loop.run_in_executor(None, lambda: env_net.connect(container))

        return container.id

    async def _start_traffic_simulator(
        self, env_id: uuid.UUID, app_type: str, net_name: str
    ) -> None:
        """Start the traffic simulator container alongside the app container."""
        container_name = f"env-{env_id}-traffic"
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(
                None,
                lambda: self._docker.containers.run(
                    "cyberforge/traffic-simulator:latest",
                    name=container_name,
                    network=net_name,
                    environment={
                        "TARGET_URL": f"http://env-{env_id}-app:8080",
                        "APP_TYPE": app_type,
                        "ATTACKER_RATIO": "0.0",
                    },
                    detach=True,
                ),
            )
        except Exception as exc:
            # Non-fatal: log and continue — env still runs without traffic sim
            logger.warning("[traffic_sim] %s — failed to start: %s", env_id, exc)

    async def _health_check(self, env_id: uuid.UUID, url: str, timeout: int = 60) -> bool:
        """Poll GET /health every 2s until 200 or timeout."""
        async with httpx.AsyncClient() as client:
            for _ in range(timeout // 2):
                try:
                    r = await client.get(f"{url}/health", timeout=2.0)
                    if r.status_code == 200:
                        return True
                except Exception:
                    pass
                await asyncio.sleep(2)
        return False
