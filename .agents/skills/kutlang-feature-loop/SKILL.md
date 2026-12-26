---
name: kutlang-feature-loop
description: Implement or review a Kutlang feature with reproducible behavior tests and GitHub PR verification. Use for coding and PR review work in this repository.
---

# Kutlang feature loop

1. Write one observable acceptance scenario. For orchestration, keep agent output, task outcome and provider process status distinct. Build on the current interfaces and keep provider-specific behavior in adapters.
2. Preserve unrelated work. Use a clean feature branch from the target base and use a separate worktree if the active checkout has unrelated changes.
3. Exercise the public interface with a focused test. For new behavior, observe the test fail before the implementation. Use deterministic fakes at external boundaries and verify real providers separately when the change claims provider support.
4. Re-run the focused scenario, run `python -m pytest -m "slow or not slow" -q` and run `git diff --check`. State which checkout and revision were tested. The full suite needs project dependencies and ripgrep. For orchestration handoff use `python -m pytest tests/integration/orchestration/test_review_cycle.py -q`.
5. Review the diff against the acceptance scenario and repository conventions. When PR publication is authorized, include the behavior and exact test commands. Check CI and review feedback for the latest head. Fix verified findings and re-run the affected checks. Leave merge to the owner unless separately requested.

Adapted from [Matt Pocock's TDD and review workflow](https://github.com/mattpocock/skills) and [Lauren Tan's verification example](https://github.com/poteto/verification-skill-example).
