# API Coverage — GitHub Issues through GitHub CLI

| Capability | Decision | Reason |
| --- | --- | --- |
| List repository issues | INTEGRATE | All states and all pages for mirror detection and recovery of create attempts. |
| Get an issue | INTEGRATE | Verify a recorded issue result or a concrete approved target in the intended repository. |
| List comments on an issue | INTEGRATE | Search every page for a pending operation marker on the intended issue. |
| Get an issue comment | INTEGRATE | Verify a recorded comment result and its parent issue. |
| Create an issue with labels | INTEGRATE | Approved upstream creates and fork mirrors. |
| Create an issue comment | INTEGRATE | Approved evidence comments on upstream issues. |
| List or get existing repository labels | INTEGRATE | Verify approved labels before writing when necessary to preserve the approved set. |
| Update, close, lock, transfer or delete issues | OPT-OUT | Phase 05 supports creation, linking and evidence comments. |
| Update, delete or react to comments | OPT-OUT | Existing comments are read only. |
| Create, edit or delete labels | OPT-OUT | Only existing, approved labels are used. |
| Search issues across repositories | OPT-OUT | Stage 3 duplicate search belongs to Phase 06; recovery and mirror detection use scoped exhaustive lists. |
| Manage milestones, assignees, events, pull requests or other GitHub resources | OPT-OUT | Outside the approved issue and comment workflow. |
