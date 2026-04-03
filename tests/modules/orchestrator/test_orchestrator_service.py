from app.modules.orchestrator.schemas import TeardownResponse


def test_teardown_response_schema():
    resp = TeardownResponse(id="abc", status="EXPIRED")
    assert resp.id == "abc"
    assert resp.status == "EXPIRED"
