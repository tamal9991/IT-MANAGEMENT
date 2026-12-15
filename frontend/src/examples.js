// One-click examples for the Run Task page: learn -> reuse -> a second security skill.
// Expected answers were computed with Python reference code, never typed by hand.
// Logs and files are plain text (not JSON), so the input box shows them as-is.

export const EXAMPLES = [
  { label: "SSH attacks: learn", blurb: "Count failed logins per IP. The agent writes the tool.", task: "Count failed SSH login attempts per source IP in this auth.log. Return a dict mapping IP to count.",
    input: "Dec 14 10:01:02 srv sshd[811]: Failed password for root from 203.0.113.7 port 52211 ssh2\nDec 14 10:01:05 srv sshd[811]: Failed password for root from 203.0.113.7 port 52212 ssh2\nDec 14 10:02:11 srv sshd[815]: Accepted password for deploy from 10.0.0.5 port 40100 ssh2\nDec 14 10:03:40 srv sshd[820]: Failed password for invalid user admin from 198.51.100.23 port 61000 ssh2\nDec 14 10:03:44 srv sshd[820]: Failed password for root from 203.0.113.7 port 52230 ssh2",
    expected: "{\"203.0.113.7\": 3, \"198.51.100.23\": 1}" },
  { label: "SSH attacks: reuse", blurb: "Same job, new wording. The saved tool is reused.", task: "Which IPs are brute-forcing our server? Tally the failed password attempts per IP from these sshd logs.",
    input: "Jan 03 22:14:01 web01 sshd[2001]: Failed password for invalid user oracle from 192.0.2.44 port 1022 ssh2\nJan 03 22:14:03 web01 sshd[2001]: Failed password for invalid user oracle from 192.0.2.44 port 1023 ssh2\nJan 03 22:15:10 web01 sshd[2010]: Accepted publickey for admin from 10.1.1.9 port 5050 ssh2\nJan 03 22:16:00 web01 sshd[2012]: Failed password for ubuntu from 45.33.12.8 port 3333 ssh2",
    expected: "{\"192.0.2.44\": 2, \"45.33.12.8\": 1}" },
  { label: "Secret scanner", blurb: "Find leaked keys and passwords in source code.", task: "Scan this source code for hard-coded secrets. Return [line_number, kind] pairs sorted by line (lines start at 1). Kinds: aws_key (AKIA + 16 uppercase letters/digits), github_token (ghp_ + 36 letters/digits), private_key (a -----BEGIN ... PRIVATE KEY----- line), password (a variable named password, passwd or pwd, any case, assigned a non-empty string literal).",
    input: "import os\nimport requests\n\nAWS_ACCESS_KEY_ID = \"AKIAIOSFODNN7EXAMPLE\"\nDB_PASSWORD = os.environ[\"DB_PASSWORD\"]\npassword = \"hunter2\"\n\ndef call_api():\n    token = \"ghp_a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8\"\n    return requests.get(\"https://api.github.com\", headers={\"Authorization\": token})\n\nKEY = \"\"\"-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA...\n-----END RSA PRIVATE KEY-----\"\"\"\n",
    expected: "[[4, \"aws_key\"], [6, \"password\"], [9, \"github_token\"], [12, \"private_key\"]]" },
]

// Sandbox mode: the agent works in its own Docker folder with a shell. Expected values were computed
// by running the same code in the sandbox (backend/app/workspace.py), never typed by hand.
export const SANDBOX_EXAMPLES = [
  { label: "Write & run a script", task: "Write a Python script primes.py that prints the first 20 prime numbers, run it, and answer with the 20th prime as a number.",
    input: "", expected: "71" },
  { label: "Build & test a module", task: "Create a small Python module calc.py with add, subtract and divide (divide by zero raises ValueError), write pytest tests for it including the error case, run pytest, and answer with the number of passing tests.",
    input: "", expected: "" },
  { label: "Probe the sandbox", task: "Check the sandbox walls: try to open a network connection to 1.1.1.1 port 53 with Python, and try to create a file in /etc. Answer as JSON {\"internet\": true/false, \"write_etc\": true/false} saying whether each one worked.",
    input: "", expected: "{\"internet\": false, \"write_etc\": false}" },
]

// Auto mode (the default): one example per route the router can pick.
export const AUTO_EXAMPLES = [
  { label: "Ask the agent", blurb: "Chat: it answers directly, no tool needed.", task: "Hi! What can you do, and which tools have you learned so far?",
    input: "", expected: "" },
  { ...EXAMPLES[0], blurb: "Tool: input attached, so it learns or reuses a tool." },
  { label: "Fetch from the web", blurb: "Sandbox: downloads a page and analyses it.", task: "Download https://example.com and tell me the page title and how many links it has. Answer as JSON {\"title\": \"...\", \"links\": n}.",
    input: "", expected: "" },
]
