# IT Management

An AI agent for IT and security tasks that **learns from its failures**. When no saved tool fits a task, it
writes a new Python tool with tests, runs them in a Docker sandbox, saves the tool if it passes, and reuses
it next time.

## Requirements

- Python 3.12 (conda)
- Node.js 22+
- Docker, running (macOS, Windows or Linux)
- An API key from [OpenRouter](https://openrouter.ai) or any OpenAI-compatible provider

## Setup

Run these from the project folder.

- **Create the Python environment**
  ```bash
  conda create -n skillforge python=3.12 -y
  conda activate skillforge
  ```
- **Install the backend**
  ```bash
  cd backend
  python -m pip install -r requirements.txt
  ```
- **Add your API key**: copy the example file, then set `LLM_API_KEY` in `.env`
  ```bash
  cp .env.example .env
  ```
- **Check the key** (makes one real API call)
  ```bash
  python -m app.llm
  ```
- **Install the frontend**
  ```bash
  cd ../frontend
  npm install
  ```

## Run

Use two terminals, both starting in the project folder.

- **Terminal 1: backend**
  ```bash
  conda activate skillforge
  cd backend
  python -m uvicorn app.main:app --port 8000
  ```
- **Terminal 2: frontend**
  ```bash
  cd frontend
  npm run dev
  ```
- **Open** http://localhost:5173

The sandbox image builds itself the first time it is needed.

## Share a demo link (optional)

The app has no login, so always limit the link to your own email with `--allowed-mail`.

- **Start the tunnel** (needs [cloudflared](https://github.com/cloudflare/cloudflared))
  ```bash
  cloudflared tunnel --url http://localhost:5173 --allowed-mail you@example.com
  ```
- **Set the link** it prints as `PUBLIC_URL` in `backend/.env`, then restart the backend
- **Open the link.** It changes each time the tunnel restarts

## Deploy (Vercel + Render, free)

Render has no Docker engine, so the sandbox is off there. Chat and the pages work; writing and running tools
needs the local setup.

- **Render**: new Web Service, root directory `backend`, runtime Docker, plan Free. Variables: `LLM_API_KEY`,
  `LLM_MODEL`, `ACCESS_CODE`, `PUBLIC_URL` (the Vercel address)
- **Vercel**: new project, root directory `frontend`. Variable: `VITE_API_URL` (the Render address)

## Other commands

Run these inside `backend/`.

- **Run the tests** (no API calls)
  ```bash
  python -m pytest -q
  ```
- **Run the benchmark** (uses API quota)
  ```bash
  python -m benchmark.run --mode all
  ```
- **Run one task from the terminal**
  ```bash
  python -m app.cli "Normalise the dates" --input '"Paid 05/03/2024"'
  ```
- **Delete all learned tools**
  ```bash
  python -m app.cli --reset
  ```

## How it works

```
task → search saved tools → try → check ─ pass ─► done
              ▲                     │
              │                    fail
              │                     ▼
         save the tool ◄─ review ◄─ test ◄─ write a tool
```

- **Auto mode** picks chat, tool or sandbox for each message.
- **Tool chaining** combines up to 3 saved tools in one task.
- **Self-repair** fixes a saved tool that fails and re-tests it on past tasks.
- **Review** has a second LLM check each new tool before it is saved.
- **Sandbox mode** lets the agent run shell commands, read and write files, fetch web pages and install
  approved packages.

## Security

- All generated code runs in Docker with no network, no host folders, no root and limited memory and CPU.
- Web pages are fetched by the backend, only from public sites whose full URL is in the task.
- The API key stays in `backend/.env`, which git ignores.
- There are no user accounts. A deployed copy needs an `ACCESS_CODE`.

## Settings (`backend/.env`)

| Variable | Meaning |
|---|---|
| `LLM_BASE_URL` | API address of the provider |
| `LLM_API_KEY` | Your API key |
| `LLM_MODEL` | Model name |
| `LLM_CACHE` | `1` saves replies on disk to save quota |
| `CRITIC` | `1` turns on the second LLM review |
| `FETCH_ALLOWED_DOMAINS` | Optional extra sites the agent may fetch, separated by commas |
| `PUBLIC_URL` | Exact https address of the UI when shared online |
| `ACCESS_CODE` | Password for the API, 12+ characters; required when deployed |

## Project layout

- `backend/app/`: API, agent, sandbox and tool library
- `backend/benchmark/`: benchmark tasks and runner
- `backend/tests/`: test suite
- `frontend/src/`: React UI
