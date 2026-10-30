# Context Engine UI Implementation Plan

**Goal:** Deliver the supplied frontend specification with the reference's soft glass, lavender palette, and luminous assistant core.
**Architecture:** Keep React/Vite and existing PromptInput. Separate app shell, decision details, and display sanitization. Use local CSS artwork and system fonts.
**Constraints:** No Python or test changes, no remote assets, no rendered vendor/model names. Preserve mode/effort mappings and build to ../web.

- [x] Redesign shell, empty state, example cards, source information, and both themes.
- [x] Preserve conversation API flows; improve busy handling, feedback errors, status, and keyboard support.
- [x] Refine details: citation scrolling, responsive sheet focus, overview, comparisons, and nested trace.
- [x] Build frontend; exercise six real example questions, feedback, citations, modes, mobile/theme behavior; run existing Python tests.

Review focus: service unavailable, duplicate sends during loading, repeated citation navigation, arbitrary trace/model strings, 375px overflow.

## Verification

- `cd frontend && npm run build`: passed, TypeScript clean, writes `web/`.
- `.venv/bin/pytest -q`: 107 passed, 2 deselected.
- Browser: six live example questions; rate limit answered citing T-09; vague question clarification; parental leave withheld.
- Live B1/Max Effort, B0/Low, Adaptive/Medium requests preserve mappings.
- Citation selection/reselection, both feedback values, nested trace display, source dialog, theme changes, mobile focus trapping, and inline network errors pass.
- No external browser asset requests; no browser runtime errors. Checked 375px width and 375×300 composer visibility.
- Independent review: fixed current-status coupling to historical answers, structural trace metadata redaction, and small-height composer layout.
- Python source and tests remain untouched.
