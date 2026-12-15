# IT Management: demo script (about 7 minutes)

**Before:**
1. Start **OrbStack / Docker** (without it no code can run, and Settings shows the sandbox as Off).
2. Backend: `cd backend && uvicorn app.main:app --port 8000`
3. Frontend: `cd frontend && npm run dev`, then open http://localhost:5173
4. Run the benchmark beforehand so its tab has data.

## 1. Fresh start (15 s)
**Settings → Reset skill library** (click twice), then **New chat**. The **Tools** page is empty.
> "The agent starts with no tools at all."

## 2. Auto mode: it talks (20 s)
The mode switch under the input is on **Auto**. Click the **Ask the agent** card and press Enter.
The first step says *Auto mode picked: Chat*, and it answers directly in 1 LLM call (no tool, no sandbox).
> "One LLM call reads each message and picks: chat, a tool, or the sandbox."

## 3. Security task: it learns (about 1 min)
Click the **SSH attacks: learn** card (task, `auth.log` input and expected answer are filled in) and
press Enter. Auto picks **Tool** because data is attached. Narrate the steps as they appear:
1. *Searched the tool library*: nothing fits, so no LLM call is spent on an attempt.
2. *Wrote a new tool*: the LLM writes a log parser **and its own tests**. It never sees the expected answer.
3. *Tests passed in the sandbox*: pytest ran inside a fresh Docker container.
4. *Saved to the tool library* → *Verified* → **Solved** with `count_failed_ssh_attempts`.

## 4. Different server, different wording: it reuses (10 s)
Switch to **Tool**, click the **SSH attacks: reuse** chip ("Which IPs are brute-forcing our server?").
Solved in **1 attempt, about 4 s** (vs about 60 s the first time), no new code.
> "Semantic search matched the tool even though the wording is different."

Expand **Worked for … · N steps** and click **Wrote a new tool** (in the first run) to show the real
code and the pytest output.

## 5. Sandbox: it runs code and uses the web (1 min)
Back on **Auto**, click **Fetch from the web** ("Download https://example.com…"). Auto picks
**Sandbox**. Steps: *Started a Docker sandbox* → *Fetched https://example.com* → `$ python3 …` → result.
> "Code in the container has no internet. Only the fetch_url tool can download, and the backend blocks
> localhost, the home network and cloud-metadata addresses."

Optional: switch to **Sandbox** and click **Build & test a module**: it writes `calc.py`, writes pytest
tests, runs them and reports how many passed.

## 6. Proof the sandbox is safe (30 s)
**Settings → Sandbox**: badge **On**, the limits (no network, read-only system, 512 MB, not root).
Click **Run check**: write, read, shell, list and web download pass; "no internet" and "writing
outside /work" are confirmed blocked.
Optional: **Sandbox → Probe the sandbox** shows the agent itself trying to reach the internet and
write to `/etc`, and failing.

## 7. Tools, Tasks, Analytics (45 s)
- **Tools**: the tool it wrote, its tests, use and success counts. In the benchmark library,
  `list_mount_points_over_threshold` shows v1 → v2 → v3: weak versions were replaced; failing tools are retired.
- **Tasks**: every run with a *Learned / Reused / Sandbox* chip; filter by kind; open one for all steps.
- **Analytics**: attempts and LLM calls per task drop once tools exist.

## 8. Benchmark (1 min)
Cold (empty library every time) vs trained (learned from 10 training tasks first) on the same 15
unseen tasks: **14/15 → 15/15 solved, 2.1 → 1.1 LLM calls, 62 s → 11 s**.
> "Other agents solve every task from scratch. This one turns each solved task into a tested, reusable tool."

## Backup plan
- API slow or down: cached replies (`LLM_CACHE=1`) replay the example buttons instantly (same text).
- Docker not running: start OrbStack, then Settings → Sandbox → **Run check** should show all pass.
