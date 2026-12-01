# Updating the source register

1. Open the linked RBI page and confirm the document title, circular/direction number, publication date, effective-date clause, applicability, amendments, and repeal or saving language. Prefer RBI notifications, master directions, circular indexes, or RBI-hosted reports over third-party summaries.
2. Check whether the page is a binding direction/circular or a report, consultation, speech, FAQ, or other publication. Record the document form and authority class separately; a report or proposal is not binding merely because RBI published it.
3. Check the current consolidated instrument and any newer amendments before assigning a status. Record scope-specific status explicitly (for example, a current general direction versus a later instrument consolidated for a defined regulated-entity class). Do not infer that a document remains active solely because its old page is still accessible.
4. Update `last_checked` to the date the source and its status were verified in ISO format (`YYYY-MM-DD`). Preserve the original publication date. If the effective date is not specified or cannot be confirmed, write `Not stated` or `Not confirmed`; do not guess.
5. Keep replaced or repealed sources as historical records. Update the `status` and `topic_or_status_notes`, and add a separate row for the successor document so the sequence remains auditable.
6. If official sources disagree, the current status is unclear, or an amendment is pending, mark the status `Disputed` or `Needs verification`, describe the exact uncertainty in the notes, and leave resolution to a human reviewer.
7. Validate the CSV after editing: each row should have the same number of columns, a functioning primary-source URL, an explicit status, and a checked date. Avoid copying personal data or relying on secondary commentary as the sole source.

## Status vocabulary

- `Current` — source page or current consolidated instrument indicates it remains in force for the stated scope.
- `Repealed` / `Superseded` — a primary source explicitly identifies repeal/replacement or a successor has clearly displaced it for the stated scope.
- `Historical` — retained for context but not represented as current binding instruction.
- `Disputed` / `Needs verification` — source evidence is incomplete or conflicting; do not state a settled legal status.

These labels are research metadata, not legal conclusions. Record the source statement and relevant scope in the notes.
