# AI-Recruitment-Candidate

**HireWise AI** is the product name for this recruitment-intelligence portfolio project. It parses
resumes, extracts skills and experience, compares candidates with job requirements, produces
explainable scores, and supports recruiter shortlisting with resume-grounded evidence.

| Layer | Tech |
|---|---|
| Backend | **Python 3.12**, FastAPI, REST (`/api/v1`, Swagger at `/docs` in development) |
| Database | **MongoDB Atlas** (Motor, async); in-memory mongomock fallback for local development |
| LLM | **Groq API** (`llama-3.3-70b-versatile`, fallback to `llama-3.1-8b-instant`) via LangChain |
| Agents | **LangGraph** — screening agent with self-verification loop + recruiter assistant |
| RAG / Vector DB | **ChromaDB** (persistent), MiniLM ONNX embeddings (free, CPU) with hash-embedding fallback |
| Frontend | Hand-built HTML + CSS + vanilla JS (ES modules), served by FastAPI — no build step |

## Quick start

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cd .. && ./run.sh
```

Windows PowerShell:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
cd ..
.\run.ps1
```

Set `GROQ_API_KEY` and `MONGODB_URI` in `backend/.env` to enable Groq assessments and persistent
MongoDB storage. Without them, the local demo uses rule-based analysis and ephemeral in-memory
storage.
This project has no login or access control. Use synthetic demo data only in a publicly reachable
deployment; anyone who can reach the app can view, upload, modify, and delete candidate data.
Open **http://localhost:8000** → click **Load demo data** → **Run AI screening**. If you open the
frontend with VS Code Live Server on its default port (5500), it sends API requests to the backend
on `http://127.0.0.1:8000`; keep the backend running on that port.

## Docker deployment

The root `Dockerfile` builds the API and serves the bundled frontend on the same origin:

```bash
docker build -t ai-recruitment-candidate .
docker run --rm -p 8000:8000 \
  -e APP_ENV=production \
  -e CORS_ORIGINS='https://your-domain.example' \
  -e GROQ_API_KEY=your_groq_key \
  -e MONGODB_URI='mongodb+srv://...' \
  -e MONGODB_DB=talentlens \
  -v talentlens-chroma:/app/backend/data \
  ai-recruitment-candidate
```

The MongoDB database and Chroma volume keep their existing `talentlens` names so current data
continues to work after the product rename.

The container requires MongoDB. `CORS_ORIGINS` must contain only exact frontend origins. The image
runs as a non-root user and checks `/healthz`; API docs are disabled in production. Mount
persistent storage at `/app/backend/data` for Chroma. Set `PORT` on platforms that assign a dynamic
port.

Do not use this unauthenticated deployment with real resumes or candidate data. For production
recruiting use, add authentication and authorization plus per-user or per-tenant data isolation.
Use TLS, configure backups and data-retention policies, and never include `.env` files or
credentials in the image.

### Optional integrations
1. **Groq** – https://console.groq.com/keys → `GROQ_API_KEY=` in `backend/.env`.
2. **MongoDB Atlas** – create a cluster → *Database Access* (user) → *Network Access* (allow your IP) →
   *Connect → Drivers* → copy the `mongodb+srv://…` string into `MONGODB_URI=`.

Without these integrations, the app still runs locally in **rule-based mode** (taxonomy matching,
deterministic scoring, in-memory database); the sidebar shows which integrations are live. The
first start with `EMBEDDING_BACKEND=auto` attempts to download the ~80 MB MiniLM model; if that is
unavailable, it falls back to hash embeddings.

## How screening works (LangGraph)

```
skill_match → experience_eval → education_eval → retrieve_evidence (RAG / Chroma)
   → llm_assess (Groq)  ─┐
   → heuristic_assess    ├→ verify_evidence ──(quotes not in resume?)──► llm_assess (retry, once)
                         ┘                └────────────► finalize
```
* **Skills** – taxonomy canonicalisation (`k8s`→kubernetes), implication (Django ⇒ Python), family partial credit; must-haves weigh 3×.
* **Experience** – overlap-merged dates, years *relevant* to the role vs. required.
* **Semantic fit** – JD ↔ resume passages similarity from the vector DB.
* **AI quality** – LLM holistic fit (depth, recency, impact) with strengths/gaps/red-flags.
* **Evidence grounding** – every quote the LLM cites is verified verbatim against the resume; unverifiable quotes are dropped and the agent retries.
* **Explainable ranking** – five component scores (0-100) × adjustable weights; re-rank instantly in the UI (no LLM calls). Knock-out rule: <50 % of must-haves ⇒ score capped at 55.
* **Fairness** – *Blind review* redacts names and contact details before LLM profile extraction and screening, sanitises retrieved passages, masks them in the UI and HireWise Guide, and anonymizes CSV exports. Comparison falls back to deterministic scoring in blind mode; interview prompts omit candidate identity. Prompts forbid protected attributes. Decisions are human-made and audited; blind mode is a review aid, not a substitute for bias audits.

## REST API (`/api/v1`) — full interactive docs at `/docs` in development

| Area | Endpoints |
|---|---|
| System | `GET /system/status` · `POST /system/llm-ping` · `POST /system/seed-demo` |
| Jobs | `POST /jobs/analyze` (AI: JD → requirements) · `POST/GET /jobs` · `GET/PUT/DELETE /jobs/{id}` |
| Candidates | `POST /candidates/upload` (PDF/DOCX/TXT/MD, multi) · `POST /candidates/text` · `GET /candidates` · `GET /candidates/search/semantic` (RAG) · `GET /candidates/{id}` · `GET /candidates/{id}/similar` · `DELETE /candidates/{id}` |
| Screening | `POST /screening/run` (async) · `GET /screening/runs/{run_id}` · `GET /screening/jobs/{job}/ranking` · `POST /screening/jobs/{job}/rerank` (weights + filters) · `GET /screening/jobs/{job}/skill-gap` · `GET /screening/jobs/{job}/candidates/{cid}` (evidence + agent trace) · `POST …/interview-kit` · `POST /screening/compare` · `DELETE /screening/jobs/{job}` |
| Shortlist | `PUT /shortlist/{job}/{cid}/decision` · `POST …/notes` · `GET /shortlist/{job}/board` · `GET /shortlist/{job}/audit` · `GET /shortlist/{job}/export.csv` |
| HireWise Guide | `POST /copilot/ask` (existing API route; plan → tool → grounded answer) |
| Analytics | `GET /analytics/overview` |

Resume uploads are considered duplicates only when their normalized text matches. Different
candidates may share a name or email address.

## Project layout
```
backend/app/  main.py config.py database.py schemas.py demo_data.py
  agents/     screening_graph.py  copilot_graph.py        # LangGraph
  services/   llm.py vector_store.py resume_parser.py skills.py scoring.py
              screening_service.py job_analyzer.py interview.py candidate_service.py
  routers/    system jobs candidates screening shortlist copilot analytics
backend/tests/  20 backend tests (API, resume parsing, duplicate handling, mocked-Groq path)
frontend/     index.html  css/styles.css  js/{app,api,state,ui}.js  js/pages/*.js
```

## Tests

```powershell
cd backend
python -m pytest -q
```

GitHub Actions runs the backend tests and builds the Docker image on pushes and pull requests.

## Publish to GitHub

Create an empty GitHub repository named **AI-Recruitment-Candidate**. From the project root:

```powershell
git status --short
git check-ignore -v backend\.env
git add .
git diff --cached --name-only
git diff --cached --check
git commit -m "Initial AI-Recruitment-Candidate project" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
git remote add origin https://github.com/YOUR-USERNAME/AI-Recruitment-Candidate.git
git push -u origin main
```

Review the staged filenames before committing. `backend\.env` and local vector data are ignored;
never publish credentials, real resumes, or candidate data.

## Notes
* Groq usage may be subject to provider quotas and rate limits; the client retries with back-off and falls back to the 8B model. For big batches set `GROQ_MODEL=llama-3.1-8b-instant` and keep `SCREENING_CONCURRENCY=2`.
* Scanned (image-only) PDFs aren't OCR'd; upload text-based files.
* Scores support — not replace — human judgement.
