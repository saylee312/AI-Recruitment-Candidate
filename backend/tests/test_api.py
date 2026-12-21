import json
import time

import pytest

API = "/api/v1"


def test_app_is_accessible_without_login(client):
    assert client.get("/").status_code == 200
    assert client.get(f"{API}/system/status").status_code == 200
    assert client.get("/login").status_code == 404
    assert client.get(f"{API}/auth/session").status_code == 404


def test_live_server_cors_does_not_require_credentials(client):
    response = client.options(
        f"{API}/system/status",
        headers={
            "Origin": "http://127.0.0.1:5500",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5500"
    assert "access-control-allow-credentials" not in response.headers


def test_production_settings_allow_public_access_but_require_persistence_and_specific_cors():
    from app.config import Settings, validate_settings

    settings = Settings(
        app_env="production",
        mongodb_uri="mongodb://example.invalid",
        cors_origins="https://hirewise.example",
    )
    validate_settings(settings)

    settings.cors_origins = "*"
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_settings(settings)

    settings.cors_origins = "https://hirewise.example"
    settings.mongodb_uri = ""
    with pytest.raises(RuntimeError, match="MONGODB_URI"):
        validate_settings(settings)


def test_candidates_with_same_name_and_email_are_distinct_unless_resume_text_matches(client):
    first_text = (
        "Jordan Lee\njordan.family@example.test\n"
        "Backend engineer with five years of Python experience. Built payment APIs at Northstar "
        "and maintained PostgreSQL services for a retail platform."
    )
    second_text = (
        "Jordan Lee\njordan.family@example.test\n"
        "Data analyst with three years of SQL experience. Created forecasting dashboards at "
        "Harbor Labs and automated weekly reporting for finance."
    )
    candidate_ids = []
    try:
        first = client.post(
            f"{API}/candidates/text",
            json={"text": first_text, "filename": "jordan-backend.txt"},
        )
        second = client.post(
            f"{API}/candidates/text",
            json={"text": second_text, "filename": "jordan-analyst.txt"},
        )

        assert first.status_code == 201 and first.json()["status"] == "created"
        assert second.status_code == 201 and second.json()["status"] == "created"
        first_id = first.json()["candidate"]["id"]
        second_id = second.json()["candidate"]["id"]
        candidate_ids.extend([first_id, second_id])
        assert first_id != second_id

        repeated = client.post(
            f"{API}/candidates/text",
            json={"text": first_text, "filename": "jordan-copy.txt"},
        )
        assert repeated.status_code == 201
        assert repeated.json()["status"] == "duplicate"
        assert repeated.json()["candidate"]["id"] == first_id
    finally:
        for candidate_id in candidate_ids:
            client.delete(f"{API}/candidates/{candidate_id}")


def wait_run(client, run_id, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = client.get(f"{API}/screening/runs/{run_id}").json()
        if r["status"] == "completed":
            return r
        time.sleep(0.3)
    raise AssertionError("run did not finish")


@pytest.fixture(scope="module")
def seeded(client):
    r = client.post(f"{API}/system/seed-demo")
    assert r.status_code == 200, r.text
    return r.json()


def test_status(client):
    s = client.get(f"{API}/system/status").json()
    assert s["agent_framework"] == "langgraph" and s["vector_store"]["engine"] == "chromadb"


def test_job_analyze_heuristic(client):
    r = client.post(f"{API}/jobs/analyze", json={"description": "Senior Data Engineer. 6+ years experience. Must know Python, SQL, Airflow and Spark. Nice to have: Kafka. Bachelor degree."})
    d = r.json()["requirements"]
    assert {"python", "sql", "airflow", "spark"} <= set(d["must_have_skills"])
    assert "kafka" in d["nice_to_have_skills"] and d["min_years_experience"] == 6 and d["education_level"] == "bachelor"


def test_seed_and_dedupe(client, seeded):
    assert seeded["candidates_total"] == 8
    again = client.post(f"{API}/system/seed-demo").json()
    assert again["candidates_added"] == 0  # duplicates are detected


def test_resume_parsing(client, seeded):
    items = client.get(f"{API}/candidates").json()["items"]
    aarav = next(c for c in items if "Aarav" in c["name"])
    assert aarav["years"] >= 7 and "fastapi" in aarav["skills"] and "kubernetes" in aarav["skills"]
    assert aarav["email"] == "aarav.mehta@example.com"


def test_upload_txt_and_validation(client):
    files = [("files", ("new.txt", b"Jane Doe\njane@example.org\nPython developer with 3 years of experience.\nSkills: Python, SQL, Docker\n" * 2, "text/plain")),
             ("files", ("bad.exe", b"MZ", "application/octet-stream"))]
    r = client.post(f"{API}/candidates/upload", json=None, files=files).json()
    assert r["created"] == 1 and r["failed"] == 1


def test_screening_ranking_rule_based(client, seeded):
    jid = seeded["job_id"]
    run = client.post(f"{API}/screening/run", json={"job_id": jid, "force": True}).json()
    assert run["total"] >= 8
    done = wait_run(client, run["run_id"])
    assert done["failed"] == 0
    rank = client.get(f"{API}/screening/jobs/{jid}/ranking").json()["ranking"]
    names = [r["name"] for r in rank]
    assert names[0].startswith("Aarav"), names          # best fit is the senior FastAPI/AWS/MongoDB engineer
    assert names.index("Karthik Menon") > 4              # frontend engineer ranks low
    assert rank[0]["overall"] > rank[-1]["overall"] + 25
    sneha = next(r for r in rank if r["name"].startswith("Sneha"))
    assert sneha["recommendation"] in ("weak_match", "partial_match")
    assert [r["rank"] for r in rank] == list(range(1, len(rank) + 1))


def test_rerank_weights_changes_order(client, seeded):
    jid = seeded["job_id"]
    a = client.post(f"{API}/screening/jobs/{jid}/rerank", json={"weights": {"skills": 1, "experience": 0, "semantic": 0, "education": 0, "quality": 0}}).json()
    b = client.post(f"{API}/screening/jobs/{jid}/rerank", json={"weights": {"skills": 0, "experience": 1, "semantic": 0, "education": 0, "quality": 0}}).json()
    assert [r["candidate_id"] for r in a["ranking"]] != [r["candidate_id"] for r in b["ranking"]]
    f = client.post(f"{API}/screening/jobs/{jid}/rerank", json={"required_skills": ["kafka"]}).json()
    assert 0 < f["count"] < a["count"]


def test_detail_evidence_and_trace(client, seeded):
    jid = seeded["job_id"]
    top = client.get(f"{API}/screening/jobs/{jid}/ranking").json()["ranking"][0]
    d = client.get(f"{API}/screening/jobs/{jid}/candidates/{top['candidate_id']}").json()
    s = d["screening"]
    assert d["rank"] == 1 and s["agent_trace"][0]["step"] == "skill_match"
    assert any(m["evidence"] for m in s["skills"]["matched"])
    assert [t["step"] for t in s["agent_trace"]][-1] == "finalize"


def test_skill_gap_compare_kit(client, seeded):
    jid = seeded["job_id"]
    g = client.get(f"{API}/screening/jobs/{jid}/skill-gap").json()
    assert g["pool_size"] >= 8 and any(s["skill"] == "fastapi" for s in g["skills"])
    rank = client.get(f"{API}/screening/jobs/{jid}/ranking").json()["ranking"]
    ids = [r["candidate_id"] for r in rank[:3]]
    c = client.post(f"{API}/screening/compare", json={"job_id": jid, "candidate_ids": ids}).json()
    assert c["winner"] == ids[0] and len(c["candidates"]) == 3
    k = client.post(f"{API}/screening/jobs/{jid}/candidates/{rank[-1]['candidate_id']}/interview-kit").json()
    assert k["gap_probes"]


def test_decisions_board_audit_export(client, seeded):
    jid = seeded["job_id"]
    rank = client.get(f"{API}/screening/jobs/{jid}/ranking").json()["ranking"]
    cid = rank[0]["candidate_id"]
    assert client.put(f"{API}/shortlist/{jid}/{cid}/decision", json={"status": "shortlisted", "note": "great fit"}).status_code == 200
    client.post(f"{API}/shortlist/{jid}/{cid}/notes", json={"note": "call on Monday"})
    b = client.get(f"{API}/shortlist/{jid}/board").json()
    assert b["counts"]["shortlisted"] == 1
    assert client.get(f"{API}/shortlist/{jid}/audit").json()[0]["status"] == "shortlisted"
    csv_text = client.get(f"{API}/shortlist/{jid}/export.csv").text
    assert "Aarav" in csv_text
    blind_csv = client.get(f"{API}/shortlist/{jid}/export.csv?only_shortlisted=false&blind=true").text
    assert "Aarav" not in blind_csv and "aarav.mehta@example.com" not in blind_csv and "Candidate 1" in blind_csv
    assert client.put(f"{API}/shortlist/{jid}/nope/decision", json={"status": "rejected"}).status_code == 404


def test_semantic_search_similar_copilot_analytics(client, seeded):
    jid = seeded["job_id"]
    r = client.get(f"{API}/candidates/search/semantic", params={"q": "LLM RAG pipelines with vector databases"}).json()
    top3 = [x["name"] for x in r["results"]][:3]
    assert "Ananya Rao" in top3 and "Aarav Mehta" in top3
    cid = r["results"][0]["id"]
    assert client.get(f"{API}/candidates/{cid}/similar").json()["similar"]
    a = client.post(f"{API}/copilot/ask", json={"question": "Who are the top 3 candidates?", "job_id": jid}).json()
    assert a["tool"] == "top_ranked" and "Aarav" in a["answer"]
    a2 = client.post(f"{API}/copilot/ask", json={"question": "Which skills are we missing in the pool?", "job_id": jid}).json()
    assert a2["tool"] == "skill_gap"
    o = client.get(f"{API}/analytics/overview").json()
    assert o["totals"]["screened"] >= 8 and len(o["score_distribution"]) == 10


def test_blind_mode_redacts(client, seeded, monkeypatch):
    from app.agents.screening_graph import redact
    t = redact("Aarav Mehta aarav@x.com +91 98765 43210 built things", {"name": "Aarav Mehta"})
    assert "Aarav" not in t and "@" not in t and "98765" not in t

    jid = seeded["job_id"]
    candidate = next(c for c in client.get(f"{API}/candidates").json()["items"] if c["name"] == "Aarav Mehta")
    run = client.post(f"{API}/screening/run", json={"job_id": jid, "candidate_ids": [candidate["id"]], "force": True, "blind": True}).json()
    wait_run(client, run["run_id"])
    report = client.get(f"{API}/screening/jobs/{jid}/candidates/{candidate['id']}").json()["screening"]
    retrieved = " ".join(chunk["text"] for chunk in report["retrieved"])
    assert "Aarav" not in retrieved and "aarav.mehta@example.com" not in retrieved and "98765" not in retrieved

    copilot = client.post(f"{API}/copilot/ask", json={"question": "Who are the top 3 candidates?", "job_id": jid, "blind": True}).json()
    assert "Aarav" not in copilot["answer"]
    assert all(source["name"].startswith("Candidate ") for source in copilot["sources"])

    from app.config import get_settings
    from app.services.llm import llm
    monkeypatch.setattr(get_settings(), "groq_api_key", "test-key")

    prompts = []

    async def capture_interview_prompt(system, user, **kwargs):
        prompts.append(user)
        assert "Aarav" not in user
        return {"technical": [], "behavioral": [], "gap_probes": []}

    monkeypatch.setattr(llm, "json_call", capture_interview_prompt)
    ids = [row["candidate_id"] for row in client.get(f"{API}/screening/jobs/{jid}/ranking").json()["ranking"][:2]]
    comparison = client.post(f"{API}/screening/compare", json={"job_id": jid, "candidate_ids": ids, "blind": True}).json()
    assert comparison["source"] == "rule-based"
    assert "Aarav" not in comparison["verdict"] and all(row["name"].startswith("Candidate ") for row in comparison["candidates"])
    client.post(f"{API}/screening/jobs/{jid}/candidates/{candidate['id']}/interview-kit")
    assert prompts and "Aarav" not in prompts[0]


def test_blind_upload_does_not_send_identity_to_llm(client, monkeypatch):
    from app.config import get_settings
    from app.services.llm import llm

    monkeypatch.setattr(get_settings(), "groq_api_key", "test-key")
    prompts = []

    async def fake_json_call(system, user, **kwargs):
        prompts.append(user)
        return {}

    monkeypatch.setattr(llm, "json_call", fake_json_call)
    resume = b"Jordan Example\njordan@example.org\n+1 415 555 0134\nSenior Python engineer with 5 years experience. Skills include Python and FastAPI."
    response = client.post(
        f"{API}/candidates/upload",
        data={"blind": "true"},
        files=[("files", ("jordan.txt", resume, "text/plain"))],
    )
    assert response.status_code == 201
    assert response.json()["created"] == 1
    assert prompts and "Jordan" not in prompts[0] and "jordan@example.org" not in prompts[0] and "415 555" not in prompts[0]


# ------------------------------------------------------------------ LLM path with a fake Groq
def test_llm_path_with_self_correction(client, seeded, monkeypatch):
    from app.services import llm as llm_mod
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "groq_api_key", "fake")
    calls = {"n": 0}

    async def fake_invoke(self, system, user, **kw):
        calls["n"] += 1
        if "resume parser" in system:
            raise llm_mod.LLMUnavailable("skip")  # parsing falls back to heuristics
        if "screening assessment" in system:
            if "CORRECTION" not in user:  # 1st attempt: hallucinated evidence
                return json.dumps({"fit_score": 90, "summary": "Great.", "confidence": 0.9,
                                   "strengths": [{"point": "Kubernetes guru", "evidence": "Led the migration of 400 clusters to Mars colonies"}],
                                   "gaps": [], "red_flags": []})
            return json.dumps({"fit_score": 88, "summary": "Strong backend engineer with FastAPI and AWS depth.", "confidence": 0.85,
                               "strengths": [{"point": "FastAPI at scale", "evidence": "Designed 14 FastAPI microservices handling 4M requests/day on AWS"}],
                               "gaps": [{"point": "No Go experience", "severity": "low"}], "red_flags": []})
        return json.dumps({"verdict": "Aarav is best.", "per_candidate": {}, "decision_tips": ["probe Kafka"]})

    monkeypatch.setattr(llm_mod.LLMService, "_invoke", fake_invoke)
    jid = seeded["job_id"]
    top = client.get(f"{API}/screening/jobs/{jid}/ranking").json()["ranking"][0]
    run = client.post(f"{API}/screening/run", json={"job_id": jid, "candidate_ids": [top["candidate_id"]], "force": True}).json()
    assert run["engine"] == "groq+langgraph"
    wait_run(client, run["run_id"])
    d = client.get(f"{API}/screening/jobs/{jid}/candidates/{top['candidate_id']}").json()["screening"]
    steps = [t["step"] for t in d["agent_trace"]]
    assert steps.count("llm_assess") == 2 and any("retrying" in t["detail"] for t in d["agent_trace"])   # agent self-corrected
    a = d["assessment"]
    assert a["source"] == "llm" and a["grounding"] == 1.0
    assert a["strengths"][0]["verified"] and a["strengths"][0]["evidence"].startswith("Designed 14 FastAPI")
    assert d["components"]["quality"] == 88
