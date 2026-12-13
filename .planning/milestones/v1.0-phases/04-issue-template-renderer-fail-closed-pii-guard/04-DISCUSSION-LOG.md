# Phase 4 — Issue Template Renderer & Fail-Closed PII Guard Discussion Log

> Audit trail for the `--auto` discussion. The phase context contains the decisions for planning.

**Date** 2026-12-09

## Template selection and fallback

When should the renderer return the standard scaffold?

| Option | Selected in auto mode |
| --- | --- |
| Use the configured template and fall back as a whole when omitted, missing, or unsupported. | Yes |
| Discover a form automatically or return a partially parsed form. | |

## Draft scaffold

How should the scaffold represent fields awaiting operator input?

| Option | Selected in auto mode |
| --- | --- |
| Keep headings in form order, carry field metadata and fences, and leave choices unchecked. | Yes |
| Fill defaults and attestations automatically. | |

## Scan coverage and diagnostics

What should a positive or indeterminate scan expose?

| Option | Selected in auto mode |
| --- | --- |
| Block with rule and location metadata only, and scan decoded plan strings and final outbound text. | Yes |
| Show matched snippets or scan only the literal file bytes. | |

## Planner discretion

Choose supported-subset parsing boundaries, typed interfaces and scan limits using synthetic fixtures.

## Deferred ideas

The roadmap assigns GitHub mutations and execution-time enforcement to Phase 5. No pending todos matched Phase 4.
