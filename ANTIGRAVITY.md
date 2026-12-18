# Collaborating with Antigravity (Google One Pro / `agy`)

This note explains to Claude Code (and teammates using Antigravity) what Antigravity reads automatically, and how it discovers and runs our `ux-review`, `qa-test`, `pen-test` and `maintenance` skills.

## 1. Instructions and rules Antigravity reads

Antigravity automatically discovers and loads directory rules by walking up from the working directory to the repository root (`.git`):

- **Files it loads automatically:** `AGENTS.md`, `GEMINI.md`, `.agents/rules/*.md`, and `.agents/rules.json`.
- **Files it does not load automatically:** `CLAUDE.md`.
- **What already works:** The `AGENTS.md -> CLAUDE.md` symlink at the repo root already makes Antigravity load `CLAUDE.md` automatically, and Antigravity deduplicates rules by resolved path so nothing is double-loaded.

### The 24 KB per-file limit

Antigravity reads at most 24,000 bytes of each rule file and cuts off the rest. `CLAUDE.md` is kept under 20 KB for that reason, with detail in `APPS.md`, `DESIGN.md`, `STATUS.md` and `ops/README.md`, which agents read when a task needs them. The rules that must never be broken come first in `CLAUDE.md`, so even a cut copy keeps them.

## 2. Discovering the `ux-review`, `qa-test`, `pen-test` and `maintenance` skills

Antigravity does **not** scan `.claude/skills/` by default. The repo's `.agents/skills.json` registers that folder, so `ux-review`, `qa-test`, `pen-test` and `maintenance` appear in Antigravity's skills list.

Antigravity discovers workspace skills from:

- `.agents/skills/<skill-name>/SKILL.md` (or `.agent/`, `_agents/`, `_agent/`), **or**
- Paths explicitly registered in `.agents/skills.json`.

### The setup: one copy of each skill

`.agents/skills.json` at the repo root points at `.claude/skills`:

```json
{
  "entries": [
    { "path": ".claude/skills" }
  ]
}
```

Why this works cleanly for both agents:

- **Single source of truth:** Skills stay in `.claude/skills/` with no copies to keep in sync.
- **Cross-platform:** Works on Linux, macOS, and Windows without relying on symlinks.
- **Format already compatible:** Antigravity uses progressive disclosure (loading only `name` and `description` from the YAML frontmatter at startup, then reading the full `SKILL.md` on demand). Both `.claude/skills/ux-review/SKILL.md` and `.claude/skills/qa-test/SKILL.md` already have valid `name` and `description` frontmatter and clear, tool-neutral instructions.

## 3. Running `ux-review` and `qa-test` in Antigravity

Antigravity can run both skills end-to-end with no rewrites:

- **Visual inspection of screenshots:** Antigravity's file reader natively reads PNG and other images, so it can inspect full-page screenshots from `tools/ux_shots.py` and cropped regions from `magick` directly.
- **Background dev server:** Antigravity's command runner supports daemon/background processes and task management, so `python manage.py runserver 8765 --noreload` works cleanly alongside `ux_shots.py` and `qa_*.py`.
- **Scratchpad files:** Both skills use a generic `<scratchpad>` placeholder for `ux.sqlite3` and `shots/`. In Antigravity, its per-conversation scratch directory (`~/.gemini/antigravity-cli/brain/<conversation-id>/scratch/`) and `/tmp/` are writable inside the default sandbox.
- **Terminal sandbox and network/port binding:** Antigravity runs shell commands in a sandbox by default (read/write to the workspace, `/tmp`, and its scratch directory, with no network access).
  - Commands that bind a port (`runserver`) or access the network (`pip install`, live `GEOCODER=nominatim` checks) may prompt the user to run outside the sandbox.
  - Keep preparation steps (migrations, `seed_demo`, file checks) separate from server/browser commands rather than chaining everything with `&&`, so only what needs it runs outside the sandbox.
  - Having a local `.venv/` (already in `.gitignore`) with `server/requirements.txt` and `playwright` pre-installed avoids needing network access during QA or UX runs.
- **Scripts in `tools/`:** Keeping verification logic in plain Python scripts (`tools/ux_shots.py`, `tools/qa_signin.py`, `tools/qa_device.py`, `tools/qa_sc_review.py`, etc.) is ideal because both Claude Code and Antigravity can run them identically.

## 4. Conventions for smooth handoffs between agents

This repo already follows good multi-agent habits. Keep these in place:

1. **Repo is the shared memory.** Continue recording decisions in `docs/decisions/` (one file each, with a line in `DESIGN.md`), open work and test-site state in `STATUS.md`, and runbooks in `ops/README.md`. Neither agent can see the other's private memory or chat history.
2. **Keep tool-specific configs separate.**
   - Claude Code local settings live in `.claude/settings.local.json` (git-ignored).
   - Antigravity global settings live in `~/.gemini/config/`.
   - Don't put required project workflow steps inside agent-specific hooks or MCP configs unless documented as optional; put them in `tools/` scripts or `SKILL.md` steps instead.
3. **Keep `SKILL.md` instructions tool-neutral.** Both existing skills already do this well (plain shell commands, `<scratchpad>` placeholder, no Claude-only tool names). Note that the existing note in `qa-test/SKILL.md` avoiding `$35` because of Claude's skill loader is harmless to Antigravity and fine to keep.
4. **Keep `CLAUDE.md` referencing `AGENTS.md` (and vice versa).** In `CLAUDE.md`, the note "`AGENTS.md` points here" is accurate and helpful.
