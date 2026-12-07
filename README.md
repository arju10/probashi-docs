# Probashi Docs

An AI assistant that helps overseas-recruitment agencies in Bangladesh keep every worker's paperwork on track. It tracks the seven documents each worker needs (passport, police clearance, medical, training certificate, BMET card, visa, flight ticket), warns about what is expired or about to expire, and answers questions in English or Bangla.

**Who it is for:** small manpower agencies in places like Dhaka, Cumilla and Brahmanbaria that send workers to Saudi Arabia, the UAE, Qatar, Malaysia and other countries, and currently run on Excel and WhatsApp.

> **New to this?** Start with [GUIDE.md](GUIDE.md): a step-by-step walkthrough for Ubuntu, from installing Docker to using the app.

## The problem it solves

A medical report that expires before the visa is stamped, a passport with too little validity left, or a flight booked before BMET clearance: each one costs the agency money and can lose the worker the job. Today staff find these by scrolling a spreadsheet. Probashi Docs shows the problem the day it appears, and the assistant can answer "which documents expire in two weeks?" or "what is missing for Rahim?" straight from the database.

## Business model

- **Monthly subscription per agency** (for example 1,500 BDT per month, with a worker-count tier for larger agencies).
- **One-time setup fee** for agencies that want their existing Excel sheets imported.
- **Why an agency would pay:** spreadsheets and WhatsApp send no deadline alerts, show no pipeline, and cannot answer questions. One avoided lost worker pays for months of the subscription.

## Features

| Area | What it does |
| --- | --- |
| Workers | Full CRUD, search by name / passport / phone, filter by country, stage and district, pagination |
| Documents | Per-worker checklist with states: valid, expiring, expired, missing, to verify, rejected |
| Overview | Pipeline counts per stage and a "needs attention" list of expiring documents |
| Assistant | Multi-turn chat that calls database tools and searches a knowledge base (RAG) |
| MCP server | The same tools exposed to any MCP client over HTTP (`/mcp`) and stdio |
| Roles | `admin` (agency owner) can change data; `staff` can read everything and update document status |

## Architecture

```
app/
  core/            config (pydantic-settings), database, security (JWT + argon2), errors
  integrations/
    llm/           LLM client behind a small interface (OpenAI-compatible adapter for free providers, plus Anthropic)
    embeddings/    embedding client (Hugging Face text-embeddings-inference)
  modules/         one folder per feature, each with:
    <feature>/       controllers / services / repositories / schemas / models / dependencies
    auth  workers  documents  dashboard  knowledge  chat
  agent/tools.py   database-backed tools shared by the chat agent AND the MCP server
  mcp_server/      MCP server (stdio + Streamable HTTP, JWT protected)
alembic/           migrations (0001 schema + pgvector, 0002 row-level security for Supabase)
scripts/           seed.py, ingest.py
Dockerfile, docker-compose.yml (local Postgres), docker-compose.supabase.yml (Supabase)
data/knowledge/    Markdown files that become the RAG knowledge base
frontend/          single-page web UI served at /app
```

Controllers only handle HTTP. Business rules live in services. Queries live in repositories. Everything is wired with FastAPI `Depends`.

**Data flows**

- **API:** client → controller (`/api/v1`) → `Depends` (session, user, role) → service → repository → Postgres → Pydantic response.
- **Chat + tools:** controller → chat service → LLM integration → the model decides to call a tool → the tool runs a service/repository → the result goes back to the model → the answer uses it.
- **RAG:** `scripts/ingest.py` chunks and embeds Markdown into a pgvector column. A question is embedded, the nearest chunks are fetched, and anything below the relevance cutoff counts as "not found", in which case the assistant says so.
- **MCP:** client → `/mcp` or stdio → tool, resource or prompt → the same services → database.
- **Auth:** register hashes the password (argon2). Login returns a JWT that expires. Every request checks the token and reads the user's **current role from the database**, so role changes apply immediately.

## Run it with Docker (recommended)

```bash
git clone <your-repo-url> && cd probashi-docs
cp .env.example .env
# edit .env: set JWT_SECRET_KEY (32+ chars) and LLM_API_KEY (a free Groq key works, see "Free AI setup")
docker compose up --build
```

On first start this will: start Postgres with pgvector, start the embedding service (downloads a ~470 MB model once), run Alembic migrations, seed demo data, and ingest the knowledge base.

Then open:

- App: <http://localhost:8000/app/>
- Swagger: <http://localhost:8000/docs>

Demo logins (created by the seed script): `admin@example.com` / `admin12345` and `staff@example.com` / `staff12345`. Change these for anything beyond a local demo.

Set `RUN_SEED=false` or `RUN_INGEST=false` in `.env` to skip those steps on later starts.

## Free AI setup

Only the **chat assistant** needs an AI model. Login, workers, documents, the overview, knowledge search and the MCP server all work without any key. The assistant talks to any OpenAI-compatible chat API, so you can use a free provider:

| Provider | `LLM_BASE_URL` | Notes |
| --- | --- | --- |
| Groq (default) | `https://api.groq.com/openai/v1` | Free key at console.groq.com. Model example: `llama-3.3-70b-versatile`. |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai/` | Free key from Google AI Studio. Check the current model names and limits there. |
| OpenRouter | `https://openrouter.ai/api/v1` | Choose a model marked free. |
| Ollama | `http://host.docker.internal:11434/v1` | Runs on your own computer, no account. Use a model that supports tool calling and set `LLM_API_KEY=ollama`. |

Set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` in `.env`. To use paid Anthropic instead, set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY`.

Things to know about free tiers:
- **Quotas are small and change.** When a provider says the quota is used up, the app shows "The free AI quota is used up for now. Try again in a minute."
- **Privacy.** When you ask about workers, their names, passport numbers and document dates are sent to the AI provider. Free tiers may allow the provider to use prompts to improve their models, so check each provider's terms. Use fictional data (like the seed data) with free hosted tiers, and use Ollama or a paid plan with data protection for real agency records.
- **Smaller free models make more mistakes** with tool calls than large paid ones. The assistant is told to answer only from database results, but check important details in the Workers screen.

The embedding model (multilingual E5) is open source and runs in your own Docker container, so it costs nothing.

## Use Supabase for the database

`docker-compose.yml` (above) starts its own Postgres with pgvector, which is the fully local setup. To use a hosted [Supabase](https://supabase.com) Postgres instead, use `docker-compose.supabase.yml`, which runs the backend and the embedding service and connects to your Supabase project.

1. **Create a Supabase project** and enable pgvector: Database → Extensions → `vector`, or run in the SQL editor:
   ```sql
   create extension if not exists vector with schema extensions;
   ```
   (Supabase keeps extensions in the `extensions` schema. The app works with that.)
2. **Copy the Session pooler connection string** from the project's *Connect* panel. Use the session pooler: it works from Docker and most hosts because it is IPv4 compatible and supports prepared statements. The *direct* connection (`db.<ref>.supabase.co`) is IPv6-only, so it only works if your machine or host can reach IPv6.
3. **Put it in `.env`**, as Supabase prints it. The `asyncpg` driver is added for you:
   ```
   DATABASE_URL=postgresql://postgres.<project-ref>:<PASSWORD>@<pooler-host>:5432/postgres?ssl=require
   JWT_SECRET_KEY=<32+ characters>
   LLM_API_KEY=<your free Groq key>
   ```
   URL-encode special characters in the password (`@` becomes `%40`, `$` becomes `%24`, `#` becomes `%23`).
4. **Start it:**
   ```bash
   docker compose -f docker-compose.supabase.yml up --build
   ```
   Migrations run on start and the knowledge base is ingested. The demo seed is **off** by default, because it creates users with default passwords and your database is on the internet. Set `RUN_SEED=true` once to load the demo data, after changing `SEED_ADMIN_PASSWORD` and `SEED_STAFF_PASSWORD`.

**Security.** The app uses only the database password, never Supabase's API keys. Because Supabase can expose tables in `public` through its REST API, migration `0002` turns on row-level security for every table and revokes the `anon` and `authenticated` roles' privileges. The backend connects as the table owner, which is not subject to row-level security. Do not put the `service_role` key in a frontend.

**Transaction pooler (port 6543).** Only use it if your host needs it (serverless). Set `DB_TRANSACTION_POOLER=true`, which turns off prepared statements and the app's own connection pool, and set `MIGRATION_DATABASE_URL` to a session-pooler or direct URL, because migrations should not run through transaction mode.

## Run it without Docker

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), PostgreSQL with the pgvector extension, and an embedding server.

```bash
cp .env.example .env                  # fill in DATABASE_URL, JWT_SECRET_KEY, LLM_API_KEY
uv sync
uv run alembic upgrade head           # migrations (also enables pgvector)
uv run python -m scripts.seed         # demo data
uv run python -m scripts.ingest       # knowledge base (needs the embedding server)
uv run uvicorn app.main:app --reload
```

Start an embedding server with:

```bash
docker run -p 8080:80 ghcr.io/huggingface/text-embeddings-inference:cpu-1.10 --model-id intfloat/multilingual-e5-small
```

The app refuses to start if `DATABASE_URL` or `JWT_SECRET_KEY` is missing, or if the secret is shorter than 32 characters.

## API examples

Everything is under `/api/v1`. Log in first:

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/v1/auth/login \
  -H 'content-type: application/json' \
  -d '{"email":"admin@example.com","password":"admin12345"}' | jq -r .access_token)
```

```bash
# Create a worker (admin only) -> 201
curl -X POST localhost:8000/api/v1/workers -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"full_name":"Rahim Uddin","passport_no":"A01234567","phone":"+8801711000001","district":"Cumilla","destination_country":"Saudi Arabia","job_title":"Electrician"}'

# List with filters and paging
curl "localhost:8000/api/v1/workers?country=malaysia&stage=medical&q=hossain&limit=10&offset=0" -H "Authorization: Bearer $TOKEN"

# One worker's checklist, and documents expiring within 30 days
curl localhost:8000/api/v1/workers/1/checklist -H "Authorization: Bearer $TOKEN"
curl "localhost:8000/api/v1/documents/expiring?days=30" -H "Authorization: Bearer $TOKEN"

# Update a document (admin or staff)
curl -X PATCH localhost:8000/api/v1/documents/5 -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"status":"verified","expiry_date":"2027-03-01"}'

# Chat (send the whole conversation each time; the last message must be from the user)
curl -X POST localhost:8000/api/v1/chat -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"Which documents expire in the next 14 days?"}]}'
```

| Method | Path | Who |
| --- | --- | --- |
| POST | `/auth/register`, `/auth/login`, `/auth/token` | anyone (register always creates `staff`) |
| GET | `/auth/me` | signed in |
| GET | `/workers`, `/workers/{id}`, `/workers/{id}/documents`, `/workers/{id}/checklist` | admin, staff |
| POST / PATCH / DELETE | `/workers`, `/workers/{id}` | admin |
| POST / DELETE | `/workers/{id}/documents`, `/documents/{id}` | admin |
| PATCH | `/documents/{id}` | admin, staff |
| GET | `/documents/expiring`, `/dashboard/summary`, `/knowledge/search` | admin, staff |
| POST | `/chat` | admin, staff |

Errors use one shape, `{"error": {"code": "...", "message": "..."}}`, with 201 on create, 401 for a bad or expired token, 403 for the wrong role, 404 for missing, 409 for duplicates (such as a repeated passport number), and 422 for bad input. Stack traces and raw database errors are never returned.

## MCP server

Five tools (`get_expiring_documents`, `get_worker_checklist`, `search_workers`, `get_pipeline_summary`, `search_knowledge`), one resource (`probashi://pipeline/summary`) and one prompt (`weekly_agency_report`).

- **HTTP:** `POST http://localhost:8000/mcp` with `Authorization: Bearer <token>` (the same JWT as the REST API).
- **stdio:** `uv run python -m app.mcp_server` (uses the database from `.env`). For Claude Desktop:

```json
{
  "mcpServers": {
    "probashi-docs": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/probashi-docs", "python", "-m", "app.mcp_server"]
    }
  }
}
```

## Tuning the RAG cutoff

`RAG_MIN_SCORE` decides when the assistant says "I could not find that". E5 embedding models score even unrelated text fairly high, so the default is 0.78, an estimate that you should calibrate for your own documents:

1. Sign in and call `GET /api/v1/knowledge/search?q=<a question your documents answer>`, and note the top score.
2. Do the same with an off-topic question (for example a recipe) and note that score.
3. Set `RAG_MIN_SCORE` between the two.

## Tests

```bash
createdb probashi_test
export TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/probashi_test   # the default
uv run pytest
```

The tests drop and recreate tables, so they refuse to run unless the database name ends in `test`.

The suite covers auth, database URL and pooler settings (expiry, identical login errors, no role in the token), role rules, CRUD, filters, expiring documents, error shapes, the chat tool-calling loop (with a scripted model), the "nothing found" path, and the MCP server. The LLM is replaced by a scripted fake or a fake OpenAI-style server, so tests need no API key.

## Deploying for free

See `DEPLOY.md` for three free paths (your own computer with a public link, an always-free Oracle Cloud server, or Render) with their limits. The embedding service needs about 2 GB of memory, which most free web hosts do not give, so Render alone is not recommended until embeddings can be hosted elsewhere.

## Limits

- The knowledge base in `data/knowledge/` is **sample guidance**, not legal or official advice. Requirements and fees change, so replace it with your agency's own verified notes.
- The assistant reads data and answers questions. It cannot change records; edits go through the Workers screen.
- All people, passport numbers and phone numbers in the seed data are fictional.
# probashi-docs
