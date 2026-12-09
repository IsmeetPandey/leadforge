# AGENTS.md — LeadForge Skill Instructions

Works with Google Antigravity, Codex CLI, Cursor, Windsurf, and OpenClaw.

When the user asks to find business leads, say `create` for a new lead pipeline, or shares a Google Sheet / Google Drive / Excel / CSV lead tracker:
1. Read and follow [`SKILL.md`](SKILL.md) completely.
2. Start with `python scripts/leadforge.py status --json` (check optional `--source <link_or_path>`).
3. Never guess website speed, SSL validity, WhatsApp status, emails, or Q-Scores — run `python scripts/leadforge.py run --audit ...` and let the verification scripts enforce every gate.
