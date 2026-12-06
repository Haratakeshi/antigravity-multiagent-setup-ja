---
name: antigravity-project-setup
description: Bootstrap project rules, guidelines, and subagents.
---

# Antigravity Gemini Project Bootstrapper Skill

This skill bootstraps a local repository/workspace with Antigravity plugin structure, operating constraints, subagent guidelines, local project skills, and package supply chain protections.

## How to Trigger
Invoke this skill whenever the user requests:
- "Initialize the project for Gemini"
- "Setup project guidelines"
- "Bootstrap the workspace"
- "Configure specialized subagents"
- "Prepare /antigravity-setup" or similar commands.

---

## Execution Guide

The agent must execute the zero-dependency Node.js setup bootstrapper script. There is exactly one copy of it on this machine: `~/.agent/antigravity-project-setup/setup.js`. It is not a fallback — it is the only script, together with its `templates/` directory. Do not look for a plugin-bundled `resources/` copy; none exists.

### Step 1: Gather Parameters
Retrieve the project's high-level purpose and specific technical requirements from the user's conversation history if available.
- `PURPOSE`: Brief description of the project (e.g., "Premium dashboard for analytics").
- `SPECS`: Specific constraints (e.g., "Use PostgreSQL database, deploy to Firebase App Hosting").
- Include service-readiness requirements when known: Web OGP/SEO/DB/Auth, Native app icons/store assets, Game sprites/transparent backgrounds/style references, AGY native image generation needs, deployment provider, official plugin/MCP needs.

### Step 2: Execute Setup
Run the script non-interactively using the `-y` flag to bypass CLI readline questions. The script writes into `process.cwd()`, so run it from the **project root directory** (current workspace).

```bash
SCRIPT_PATH="$HOME/.agent/antigravity-project-setup/setup.js"
if [ ! -f "$SCRIPT_PATH" ]; then
  printf 'antigravity-project-setup setup.js was not found at %s.\n' "$SCRIPT_PATH" >&2
  exit 1
fi
node "$SCRIPT_PATH" -y \
  --purpose="$PURPOSE" \
  --specs="$SPECS"
```

*Example command:*
```bash
node "$HOME/.agent/antigravity-project-setup/setup.js" -y \
  --purpose="Next.js and Tailwind e-commerce shop" \
  --specs="Use Supabase PostgreSQL and deploy to Vercel"
```

### Step 3: Verify Assets
After the script successfully completes, verify the created assets in the workspace:
1. **`GEMINI.md`**: Operating constraints — output discipline (no PASS/FAIL self-judgement), side-effect boundary, audit independence, supply chain rules, and the 24,000-byte rule-file size limit.
2. **`AGENTS.md`**: Captures directories, stack context, project type, capability hints, CLI inventory, naming rules, and bans. Antigravity reads `GEMINI.md` and `AGENTS.md` (plural) as workspace rule files; `AGENT.md` (singular) is **not** read.
3. **`.agents/plugins/project-agent-kit/plugin.json`**: Marks the generated workspace customization as an official Antigravity workspace plugin.
4. **`.agents/plugins/project-agent-kit/agents/`**: Holds generated system prompts for specialized developers, including capability research and asset pipeline specialists.
5. **`.agents/plugins/project-agent-kit/skills/capability-discovery-skill/`**: Defines official-documentation research, plugin/MCP/CLI discovery, and safe `npx` to pnpm replacement decisions.
6. **`.agents/plugins/project-agent-kit/skills/asset-pipeline-skill/`**: Defines OGP, icon, sprite, AGY native image generation, transparency, and generated image validation workflows.
7. **`.agents/plugins/project-agent-kit/skills/web-service-readiness-skill/`** when a Web app is detected: Defines OGP/SEO/DB/Auth/Deploy/Smoke Test readiness.
8. **`.agents/plugins/project-agent-kit/skills/db-setup-skill/`** when Web or DB needs are detected: Defines DB/storage selection, migrations, seeds, and validation.
9. **`.agents/plugins/project-agent-kit/skills/game-asset-pipeline-skill/`** when a game is detected: Defines style-reference sprite generation and transparency checks.
10. **`.agents/plugins/project-agent-kit/agents/quality-systems-specialist.md`**: Coordinates Security/Privacy, Observability, Test Strategy, Environment/Secrets, Release/Store, and Accessibility.
11. **`.agents/plugins/project-agent-kit/skills/security-privacy-skill/`**: Defines Auth/AuthZ, validation, CSP/CORS, PII, and privacy review readiness.
12. **`.agents/plugins/project-agent-kit/skills/observability-skill/`**: Defines logs, metrics, traces, crash/error reporting, health checks, and post-deploy monitoring.
13. **`.agents/plugins/project-agent-kit/skills/test-strategy-skill/`**: Defines risk-based unit/integration/E2E/visual/native/game test strategy.
14. **`.agents/plugins/project-agent-kit/skills/environment-secrets-skill/`**: Defines `.env.example`, env inventory, secret boundaries, and CI/deploy secret names.
15. **`.agents/plugins/project-agent-kit/skills/release-store-skill/`**: Defines versioning, changelogs, store metadata, screenshots, signing, Fastlane, and rollout checks.
16. **`.agents/plugins/project-agent-kit/skills/accessibility-skill/`**: Defines Web/Native/Game accessibility requirements and verification.
17. **`.agents/plugins/project-agent-kit/skills/deploy-skill/`**: Holds custom clean compilation and release validation workflows.
18. **`.agents/plugins/project-agent-kit/skills/second-opinion-skill/`**: Holds independent review instructions. First choice is Antigravity's built-in reviewer subagents (`second-opinion-lite` for a lightweight diff audit, `multi-agent-opinion` for security/architecture/release gates); the Claude CLI is the external-model option.
19. **`scripts/deploy.sh`**: Wraps secure dependency installation (pnpm/uv), linting, testing, and production builds.
20. **`scripts/second-opinion-review.sh`**: Runs independent review through the Claude CLI, falling back to Antigravity AGY. For terminal/CI use; inside Antigravity prefer the built-in reviewer subagents.

### Step 4: Review Capability Decisions
Check `GEMINI.md` and `AGENTS.md` for:
- AGY native image generation availability and image-generation fallback expectations.
- Claude CLI / Antigravity AGY detection.
- Project type and capability hints.
- Any Web/Native/Game/DB requirements that should be added to `--specs` and rerun if the initial prompt was underspecified.

### Step 4.5: Legacy Config Handling
If legacy `.gemini/agents/`, `.gemini/skills/`, a singular `AGENT.md`, or old generated setup files already exist in the target workspace, do **not** delete them immediately. None of those are discovered by Antigravity, so they are dead weight, but they may still hold hand-written project rules.
1. Compare them against the new `.agents/plugins/project-agent-kit/` content.
2. Migrate any project-specific local rules or custom skills that are still useful.
3. Move legacy files to a timestamped backup directory such as `.setup-backups/legacy-antigravity-setup-YYYYMMDD-HHMMSS/`.
4. Only remove the backup later after the user confirms it is no longer needed.

### Step 5: Report Success
Point the user to the newly generated `GEMINI.md` and `AGENTS.md` files. Prompt them to check the custom subagents, run capability discovery for unresolved service requirements, and test the executable `scripts/deploy.sh` and `scripts/second-opinion-review.sh` scripts.
