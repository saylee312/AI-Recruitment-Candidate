from fastapi import APIRouter

from ..agents import copilot_graph
from ..schemas import CopilotRequest

router = APIRouter(prefix="/copilot", tags=["HireWise Guide"])


@router.post("/ask", summary="Ask HireWise Guide about your talent pool (RAG + tools)")
async def ask(body: CopilotRequest):
    return await copilot_graph.ask(body.question, body.job_id, body.history, body.blind)
