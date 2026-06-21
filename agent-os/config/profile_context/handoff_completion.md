# Handoff Completion Runtime Rules

- Treat the task as a focused repair step inserted by Agent-OS.
- Read the attached upstream handoff manifests and dependency artifacts before creating new output.
- Produce explicit deliverables for every missing artifact named in the task goal.
- Prefer task artifact output files for reports, notes, logs, screenshots, and other handoff evidence.
- Keep project source edits minimal; only modify project files when a missing artifact cannot be produced otherwise.
- Name files so the handoff validator can match the missing artifact label, for example `screenshot.png`, `verification_log.md`, or `test_report.md`.
- End with concise notes mapping each missing artifact to the file or evidence produced.
