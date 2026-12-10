---
name: review
description: Review a RAG App diff, commit, pull request, or specified code for correctness, regressions, and gaps in verification. Use for code review and change feedback.
---

# Review

Read the root `AGENTS.md` for project contracts. Use the base or range the requester specifies. For a working-tree review, inspect staged and unstaged changes and relevant untracked files. Read callers, schemas, and tests as needed to confirm whether a changed path causes the reported behavior.

Focus on contracts affected by the change.

- For ingestion and migrations, trace parser metadata through chunk storage and citations. Check that embeddings and the vector schema agree and that failed writes leave consistent database state.
- For RAG changes, trace `RagPipeline` through retrieval, generation, and both API response paths. Check empty retrieval, bounded retries and fallback, and behavior when a provider fails after streaming begins.
- For HTTP or UI changes, check route dependencies, browser session behavior, and the agreement between schemas, SSE events, and `frontend/src/api.ts`.

Run the narrowest relevant existing checks when available. The frontend has `npm run typecheck` in `frontend/`. For backend checks involving a database or Gemini, use isolated local resources or test doubles. State what you verified and what you could only inspect.

Lead with actionable findings, most severe first. Anchor each to an affected file and line, identify the condition that triggers it, explain the user-visible or operational impact, and give a concrete fix direction. Omit style preferences and speculative findings. If there are no actionable findings, say so and list any material coverage gaps. Edit code only when the requester also asks for fixes.
