import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.modules.agent.runner import AgentRunner
from app.modules.agent.findings import Finding


@pytest.mark.asyncio
async def test_runner_runs_to_completion(db):
    env_id = uuid.uuid4()
    run_id = uuid.uuid4()

    mock_brain = AsyncMock()
    mock_brain.decide.side_effect = [
        {"reasoning": "test", "attack_intent": "access another user resource", "done": False},
        {"reasoning": "done", "done": True},
    ]

    mock_playbook = AsyncMock()
    mock_playbook.run.return_value = Finding(
        vuln_type="BOLA", confidence=0.9,
        evidence="Test finding", request_log={}
    )

    mock_streamer = AsyncMock()
    mock_probe_instance = AsyncMock()
    mock_probe_instance.get.return_value = MagicMock(
        status_code=200, response_body='{"paths": {}}', response_headers={}
    )

    with patch("app.modules.agent.runner.OrchestratorBrain", return_value=mock_brain), \
         patch("app.modules.agent.runner.HTTPProbe", return_value=mock_probe_instance), \
         patch("app.modules.agent.runner.WebSocketStreamer", return_value=mock_streamer), \
         patch("app.modules.agent.runner.route_intent", return_value="BOLA"), \
         patch("app.modules.agent.runner.get_by_vuln_type", return_value=mock_playbook), \
         patch.object(AgentRunner, "_persist_finding", new_callable=AsyncMock), \
         patch.object(AgentRunner, "_persist_step", new_callable=AsyncMock):

        runner = AgentRunner(db=db, run_id=run_id, env_id=env_id)
        findings = await runner.run(
            target_url="http://target",
            app_type="fintech",
            hints=[],
        )

    assert len(findings) == 1
    assert findings[0].vuln_type == "BOLA"
    assert mock_streamer.push_complete.called
