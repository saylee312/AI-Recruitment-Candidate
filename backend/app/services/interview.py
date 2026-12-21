"""Tailored interview kit: probes the gaps and verifies the strengths found during screening."""
from .llm import llm, LLMUnavailable
from .privacy import redact_identity

SYSTEM = """You are an expert interviewer. Create a tailored interview kit for this candidate and job. Return ONLY JSON:
{"technical": [{"question": str, "why": str, "look_for": str}], "behavioral": [{"question": str, "why": str, "look_for": str}],
 "gap_probes": [{"question": str, "why": str, "look_for": str}]}
3 technical (verify claimed strengths in depth), 2 behavioral, and one gap_probe per important gap (max 4). Be specific to the evidence provided."""


async def build_kit(job: dict, row: dict, screening: dict) -> dict:
    a = screening["assessment"]
    if llm.available:
        profile = {"name": row.get("name", "")}
        strengths = [redact_identity(s["point"], profile) for s in a["strengths"]]
        gaps = [redact_identity(g["point"], profile) for g in a["gaps"]]
        flags = [redact_identity(f.get("detail", ""), profile) for f in screening.get("flags", [])]
        user = (f"JOB: {job['title']} | must-have: {job.get('must_have_skills')} | responsibilities: {job.get('responsibilities')}\n"
                f"CANDIDATE PROFILE: {redact_identity(row.get('headline', ''), profile)} - {row['years']} yrs\nSTRENGTHS: {strengths}\n"
                f"GAPS: {gaps}\nMISSING MUST-HAVE: {row['missing_must']}\nFLAGS: {flags}")
        try:
            d = await llm.json_call(SYSTEM, user, max_tokens=1400, temperature=0.4)
            d["source"] = "llm"
            return d
        except LLMUnavailable:
            pass
    tech = [{"question": f"Walk me through a project where you used {m['skill']} in production. What went wrong and how did you fix it?",
             "why": "Verifies depth behind a claimed skill", "look_for": "Concrete trade-offs, metrics, ownership"}
            for m in screening["skills"]["matched"] if m["kind"] == "must" and m["credit"] >= 0.9][:3]
    gaps = [{"question": f"The role needs {s}. Describe your closest experience and how you would ramp up.",
             "why": "Explicit must-have gap", "look_for": "Honest self-assessment, learning plan, transferable skills"}
            for s in row["missing_must"][:4]]
    beh = [{"question": "Tell me about a time you had to deliver under an ambiguous specification.", "why": "Ownership & communication",
            "look_for": "Clarifying questions, stakeholder alignment"},
           {"question": "Describe a technical disagreement with a teammate and how it was resolved.", "why": "Collaboration",
            "look_for": "Data-driven resolution, humility"}]
    return {"technical": tech, "behavioral": beh, "gap_probes": gaps, "source": "rule-based"}
