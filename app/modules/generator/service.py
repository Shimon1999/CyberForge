import uuid
from pathlib import Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.environment import Environment
from app.modules.generator.bundle_builder import BundleBuilder
from app.modules.generator.domain_customizer import DomainCustomizer
from app.modules.generator.manifest_writer import ManifestWriter
from app.modules.generator.template_loader import TemplateLoader
from app.modules.generator.vuln_injector import VulnInjector

BUNDLES_DIR = Path("bundles")


class GeneratorService:
    def __init__(
        self,
        db: AsyncSession,
        templates_dir: Path | None = None,
    ) -> None:
        self._db = db
        self._loader = TemplateLoader(templates_dir or Path("templates"))
        self._customizer = DomainCustomizer()
        self._injector = VulnInjector()
        self._builder = BundleBuilder()

    async def generate(
        self,
        app_type: str,
        vuln_types: list[str],
        ttl_minutes: int,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> uuid.UUID:
        """
        Run the full generation pipeline.
        Creates an Environment row, runs the pipeline, updates status.
        Returns env_id.
        """
        env = Environment(
            org_id=org_id,
            created_by=user_id,
            app_type=app_type,
            status="GENERATING",
            vuln_types=vuln_types,
            ttl_minutes=ttl_minutes,
        )
        self._db.add(env)
        await self._db.commit()
        await self._db.refresh(env)

        try:
            vuln_ids = [v.lower() for v in vuln_types]
            template = self._loader.load(app_type, vuln_ids)

            customized_files = await self._customizer.customize(
                base_files=template.base_files,
                meta=template.meta,
            )

            injection_results, patched_files = self._injector.inject(
                files=customized_files,
                vuln_snippets=template.vuln_snippets,
            )

            writer = ManifestWriter(self._db)
            await writer.write(
                env_id=env.id,
                injection_results=injection_results,
                meta=template.meta,
            )

            bundle = self._builder.build(files=patched_files, meta=template.meta)

            BUNDLES_DIR.mkdir(exist_ok=True)
            bundle_path = BUNDLES_DIR / f"{env.id}.zip"
            bundle_path.write_bytes(bundle.zip_bytes)

            env.status = "COMPLETED"
            env.source_bundle_path = str(bundle_path)
            env.postman_collection = bundle.postman_collection
            await self._db.commit()

        except Exception as exc:
            env.status = "ERROR"
            env.error_message = str(exc)
            await self._db.commit()

        return env.id

    async def generate_for_env(self, env_id: uuid.UUID) -> None:
        """Run generation pipeline for an already-created Environment row.

        Unlike generate(), this method does NOT create a new row — it loads
        the existing env by env_id, runs the full pipeline, and updates its status.
        """
        env = await self._db.get(Environment, env_id)
        if env is None:
            return

        try:
            vuln_ids = [v.lower() for v in env.vuln_types]
            template = self._loader.load(env.app_type, vuln_ids)

            customized_files = await self._customizer.customize(
                base_files=template.base_files,
                meta=template.meta,
            )

            injection_results, patched_files = self._injector.inject(
                files=customized_files,
                vuln_snippets=template.vuln_snippets,
            )

            writer = ManifestWriter(self._db)
            await writer.write(
                env_id=env.id,
                injection_results=injection_results,
                meta=template.meta,
            )

            bundle = self._builder.build(files=patched_files, meta=template.meta)

            BUNDLES_DIR.mkdir(exist_ok=True)
            bundle_path = BUNDLES_DIR / f"{env.id}.zip"
            bundle_path.write_bytes(bundle.zip_bytes)

            env.status = "COMPLETED"
            env.source_bundle_path = str(bundle_path)
            env.postman_collection = bundle.postman_collection
            await self._db.commit()

        except Exception as exc:
            env.status = "ERROR"
            env.error_message = str(exc)
            await self._db.commit()

    async def get_env(self, env_id: uuid.UUID) -> Environment | None:
        return await self._db.get(Environment, env_id)
