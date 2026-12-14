# The five process steps

The course grades these files (2 marks). Each one must come from actually running the
step with the coding agent, not be written afterwards. This folder only lists them;
the files themselves are created by the steps.

| # | Step | File it leaves | Who runs it | Done? |
|---|---|---|---|---|
| 1 | Grilling: the agent questions the team about the plan | `docs/grilling.md` | Gunjan, with all three present | [ ] |
| 2 | Naming: agree the words the app uses (message, query type, draft, queue, needs review…) | `CONTEXT.md` (repo root) | Gunjan | [ ] |
| 3 | PRD, then split into GitHub issues | `docs/prd.md` + GitHub issues | Gunjan | [ ] |
| 4 | Test-first building: a failing test is committed before the code that passes it | git history (see `backend/tests/`) | Everyone | [ ] |
| 5 | Code review, and the fixes it leads to | `docs/review.md` | Gunjan | [ ] |

Tip for step 4: commit the test on its own first (`git commit -m "test: …"`), then the
code (`git commit -m "feat: …"`). The commit order is the evidence.
