import json
import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import AgentFinding, AgentStep
from app.models.environment import Environment
from app.modules.agent.brain import OrchestratorBrain, route_intent
from app.modules.agent.findings import Finding, FindingsCollector
from app.modules.agent.playbooks import get_by_vuln_type
from app.modules.agent.probe import HTTPProbe
from app.modules.agent.streamer import WebSocketStreamer

logger = logging.getLogger(__name__)

MAX_STEPS = 30


class AgentRunner:
    def __init__(self, db: AsyncSession, run_id: uuid.UUID, env_id: uuid.UUID) -> None:
        self._db = db
        self._run_id = run_id
        self._env_id = env_id

    async def run(
        self,
        target_url: str,
        app_type: str,
        hints: list[str],
    ) -> list[Finding]:
        brain = OrchestratorBrain()
        probe = HTTPProbe()
        streamer = WebSocketStreamer(str(self._run_id), env_id=str(self._env_id))
        collector = FindingsCollector()

        # Set env to ATTACKING
        env = await self._db.get(Environment, self._env_id)
        if env:
            env.status = "ATTACKING"
            await self._db.commit()

        # Recon: fetch OpenAPI spec for route/field discovery
        context = await self._recon(target_url, probe, app_type)
        observations: list[str] = [f"OpenAPI spec fetched. Discovered {len(context['discovered_routes'])} routes."]

        step_number = 0
        try:
            while step_number < MAX_STEPS:
                # Brain decides next move (black-box — no OWASP names)
                decision = await brain.decide(
                    observations=observations,
                    hints=hints,
                    target_url=target_url,
                    app_type=app_type,
                )

                if decision.get("done"):
                    logger.info("[runner] %s — brain signaled done at step %d", self._run_id, step_number)
                    break

                attack_intent = decision.get("attack_intent", "")
                reasoning = decision.get("reasoning", "")

                # Intent router maps plain-English intent → playbook (brain never sees this)
                vuln_type = route_intent(attack_intent)
                if not vuln_type:
                    observations.append(f"Could not map intent to a probe: {attack_intent}")
                    step_number += 1
                    continue

                playbook = get_by_vuln_type(vuln_type)
                if not playbook:
                    step_number += 1
                    continue

                action_desc = f"Running probe for: {attack_intent}"
                finding = None
                observation_text = "No vulnerability confirmed."

                try:
                    finding = await playbook.run(target_url, probe, context)
                    if finding:
                        collector.add(finding)
                        observation_text = f"CONFIRMED: {finding.evidence}"
                        await self._persist_finding(finding)
                    else:
                        observation_text = "Probe completed — no vulnerability found via this technique."
                except Exception as exc:
                    logger.exception("[runner] %s — playbook error: %s", self._run_id, exc)
                    observation_text = f"Probe error: {exc}"

                step_number += 1
                observations.append(f"Step {step_number}: {action_desc} → {observation_text}")

                # Persist step
                await self._persist_step(step_number, reasoning, action_desc, observation_text)

                # Stream step card
                await streamer.push_step(
                    step_number=step_number,
                    thought=reasoning,
                    action=action_desc,
                    observation=observation_text,
                    finding=finding.to_dict() if finding else None,
                )

        except Exception as exc:
            logger.exception("[runner] %s — fatal error: %s", self._run_id, exc)
            await streamer.push_error(str(exc))
            raise

        # Mark env COMPLETED
        if env:
            env.status = "COMPLETED"
            await self._db.commit()

        await streamer.push_complete(findings_count=len(collector.all()))
        return collector.all()

    async def _recon(self, target_url: str, probe: HTTPProbe, app_type: str) -> dict:
        """Fetch /openapi.json to discover routes and fields."""
        context: dict = {"app_type": app_type, "discovered_routes": [], "discovered_fields": []}
        try:
            r = await probe.get(f"{target_url}/openapi.json")
            if r.status_code == 200:
                spec = json.loads(r.response_body)
                paths = spec.get("paths", {})
                context["discovered_routes"] = list(paths.keys())
                for path_data in paths.values():
                    for method_data in path_data.values():
                        props = (
                            method_data.get("requestBody", {})
                            .get("content", {})
                            .get("application/json", {})
                            .get("schema", {})
                            .get("properties", {})
                        )
                        context["discovered_fields"].extend(props.keys())
        except Exception as exc:
            logger.warning("[runner] recon failed: %s", exc)
        return context

    async def _persist_finding(self, finding: Finding) -> None:
        row = AgentFinding(
            run_id=self._run_id,
            env_id=self._env_id,
            vuln_type=finding.vuln_type,
            confidence=finding.confidence,
            request_log=finding.request_log,
            evidence=finding.evidence,
        )
        self._db.add(row)
        await self._db.commit()

    async def _persist_step(self, step_number: int, thought: str, action: str, observation: str) -> None:
        row = AgentStep(
            run_id=self._run_id,
            step_number=step_number,
            thought=thought,
            action=action,
            observation=observation,
        )
        self._db.add(row)
        await self._db.commit()
