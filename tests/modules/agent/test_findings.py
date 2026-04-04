from app.modules.agent.findings import Finding, FindingsCollector


def test_finding_to_dict():
    f = Finding(
        vuln_type="BOLA",
        confidence=0.95,
        evidence="GET /api/accounts/2 returned userA data while authenticated as userB",
        request_log={"method": "GET", "url": "http://t/api/accounts/2", "status_code": 200, "response_body": "..."},
    )
    d = f.to_dict()
    assert d["vuln_type"] == "BOLA"
    assert d["confidence"] == 0.95


def test_collector_add_and_get():
    collector = FindingsCollector()
    f = Finding(vuln_type="BOLA", confidence=0.9, evidence="...", request_log={})
    collector.add(f)
    assert len(collector.all()) == 1


def test_collector_deduplicates_same_vuln_type():
    collector = FindingsCollector()
    f1 = Finding(vuln_type="BOLA", confidence=0.7, evidence="first", request_log={})
    f2 = Finding(vuln_type="BOLA", confidence=0.95, evidence="second", request_log={})
    collector.add(f1)
    collector.add(f2)
    # Keeps the highest confidence one
    assert len(collector.all()) == 1
    assert collector.all()[0].confidence == 0.95


def test_collector_keeps_different_types():
    collector = FindingsCollector()
    collector.add(Finding(vuln_type="BOLA", confidence=0.9, evidence="...", request_log={}))
    collector.add(Finding(vuln_type="BROKEN_AUTH", confidence=0.8, evidence="...", request_log={}))
    assert len(collector.all()) == 2
