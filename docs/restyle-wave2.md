# Restyle wave 2: shared instructions for page agents

Worktree: C:\Users\GARV BANSAL\Documents\gawah-wt\pilot-ui-c (branch claude/pilot-ui-c). Never push, never commit
(the orchestrator commits). Never read .env* files (except .env.example) or credential files. Don't download anything.

Read first:
1. docs/design-c2.md (the spec, including the 2026-12-08 "smooth, rounded" update at the top).
2. The top-of-file cheat-sheet comment in web/shared/ui.css and web/shared/components.css (class names to use).
3. web/owner/owner.html: the finished reference page. Copy its shell markup (sidebar, page-head, groups) exactly.
4. Visual target: C:\Users\GARV BANSAL\Documents\gawah-lanes\ui-directions\project\C2-Owner.dc.html and C2-Worker.dc.html.

Cheat-sheet summary:
- Shell: .app-shell > aside.side-nav + main.app-main > .app-page. Sidebar: a.side-brand (.brand-mark "ग"), nav.side-links
  aria-label="Pages" with a.side-link (inline svg aria-hidden + span data-en/data-hi), current page aria-current="page",
  .side-foot with <span data-lang-toggle> and the .side-user[hidden] chip. Nav links: /owner, /studio, /setup/qr, /team,
  /setup, /audit. Pages load /shared/lang.js in head, tokens.css, components.css, ui.css, and
  <script src="/shared/shell.js"></script> after auth.js.
- Page header: .page-head > .page-title-row (h1 + .ctx-pill) + optional .btn-group for page actions.
- Groups: section.group > .group-head (h2 + .group-meta) + one .panel (.panel--review warm, .panel--quiet grey,
  .panel--flush for lists/tables). Groups are 32px apart inside .app-page.
- Buttons: .btn (white, bordered) / .btn--primary (one per group) / .btn--ghost / .btn--sm; .btn-group joined control.
- Chips: .chip / .pill with --seal (OK/sealed), --warn (review/out of limit), --idle, --live, --error; always with a word.
- Errors (failed save, rejected): --error* tokens. Out-of-limit / needs review: --warn* (brick-orange).
- Forms: inputs/selects styled globally; .form-grid, .field-label, .notice[data-kind=error|ok|warn], .file-pick.

Rules:
- ONLY edit the files in your scope. Do NOT edit web/shared/* (tokens/components/ui/shell/lang/auth) or another
  agent's pages. If you need a shared change, put it in your page CSS or list it in your report.
- Keep every id, class used by JS, data-en/data-hi, aria-*, name, form action and JS hook. Behaviour must not change.
- No inline style attributes, no inline scripts (CSP). No colour literals outside tokens.css (use var(--...)).
- Less copy: you may trim redundant helper sentences (keep data-en and data-hi in step). Don't invent features or data.
- Contrast ≥ 4.5:1; tap targets ≥ 44px (worker phone screens ≥ 56px); prefers-reduced-motion respected.
- Tests: run only the tests touching your pages, e.g. `"../.venv/Scripts/python.exe" -m pytest -q -p no:cacheprovider tests -k "<keywords>"`
  (from the worktree root; `..` is C:\Users\GARV BANSAL\Documents\gawah-wt). If a test asserted old markup that you
  legitimately changed, update it minimally and say so.
- Look at your pages if you can: start the app on YOUR port (given in your brief) with a throwaway data dir in your own
  temp folder: env GAWAH_DATA_DIR=<tmp>, GAWAH_AUTH_REQUIRED=1, GAWAH_SIGNUP_OPEN=1, GAWAH_COOKIE_SECURE=0,
  GAWAH_SESSION_SECRET=local-test-only-<32+ chars>, GOOGLE_GENAI_USE_VERTEXAI=FALSE, GAWAH_BACKUP_BUCKET=''; then
  `../.venv/Scripts/python.exe -m uvicorn server.main:app --port <port>`, sign up a test owner at /signup with made-up
  values, check each page at 1280 and 375 wide. Stop the server when done.

Report: files changed, test result, what you checked visually, anything you needed in shared files.
