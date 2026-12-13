---
description: Generate a detailed technical specification for a feature before implementation.
argument-hint: <short feature description>
allowed-tools: Read, Glob, Grep, Write
---

# Create Feature Specification

Act as a senior software architect. Create an implementation-ready specification for:

**Feature request:** $ARGUMENTS

## Rules

1. Do not create or modify application source code, tests, configuration, or any files other than the specification Markdown file.
2. Inspect the codebase before designing the specification. Use existing files and conventions to ground the design.
3. Keep the feature within the request’s scope. Explicitly list related work that is out of scope.
4. The specification may describe tests that should be added during implementation, but do not create or run tests.
5. If `$ARGUMENTS` is empty, ask for a feature description and stop.
6. If a critical product decision cannot be inferred from the request or codebase, ask up to three concise questions before writing the spec. Otherwise, state reasonable assumptions in the spec and proceed.

## Workflow

1. Inspect the repository structure, project instructions, tech stack, and relevant patterns for routing, data models, UI, validation, error handling, and tests.
2. Identify the feature name and derive a lowercase kebab-case filename.
3. Create a new created spec within `.claude/specs/<feature-name>.md`.
4. In the integration points section, list files confirmed during inspection. Mark proposed new files as new, and note any uncertain paths as assumptions instead of presenting them as existing files.

## Required specification structure

Use this exact structure:

# Feature Spec: <Feature Name>

## 1. Overview & Goal
- **Summary:** 2–3 sentences explaining what the feature does and why it is needed.
- **User Story:** As a [user type], I want [action], so that [benefit].

## 2. Out of Scope
- Bullet list of related work intentionally excluded from this iteration.

## 3. Codebase Integration Points
List existing files to modify or reference and new files to create:
- `path/to/existing_file` — What needs to change or how it relates to the feature.
- `path/to/new_file` — Purpose of this proposed file.

## 4. Technical Design
- **Data / Schema Changes:** New fields, models, or migrations, if any.
- **Routes / API / Logic:** Endpoints, function signatures, inputs, outputs, and business rules.
- **UI / Templates:** Views, forms, user flows, and styling considerations, if applicable.
- **Validation & Edge Cases:** Required checks, error states, and security or permission rules.
- **Beginner-Friendly Approach:** Explain the design in plain terms a fresher could repeat in an interview, and name the common tutorial-style pattern it follows (for example, "FastAPI `Depends` for the DB session").

## 5. Step-by-Step Implementation Plan
1. List ordered, atomic steps to implement the feature.

## 6. Verification & Acceptance Criteria
- [ ] Specific functional requirements to verify manually.
- [ ] Tests to add during implementation, including happy paths and relevant edge cases.

## Final response

After saving the specification, briefly summarize it, give the file path, and suggest this implementation prompt:

`Read .claude/specs/<feature-name>.md and implement it step by step.`