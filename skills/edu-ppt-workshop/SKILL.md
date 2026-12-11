---
name: edu-ppt-workshop
description: Review and guide teacher slide deck and lesson plan customization while protecting five non-negotiable invariants (scientific facts, learning objectives, core experiments, assessment criteria, and device safety rules).
license: Apache-2.0
metadata:
  protocol_version: "1.0.0"
  covers_skills: "PPT Workshop"
---

# PPT & Lesson Plan Workshop (红线保护下的个性化备课)

## Protected Invariants (MUST NOT BE ALTERED)
1. Scientific facts and definitions
2. Learning objectives
3. Core classroom experiments and verifiable observation steps
4. Student assessment criteria
5. Hardware safety boundaries and scientific honesty rules

## Permitted Personalization Scope
- Child-friendly teacher phrasing and storytelling (`expression`)
- Local/familiar life examples (`example`)
- Classroom questioning and engagement transitions (`interaction`, `transition`)
- Clean visual layout adjustments that preserve readability (`visual_layout`)

## Procedure
1. Require the trainee to list explicit before/after diffs with slide page numbers and edit category.
2. Call `review_ppt` (when MCP is active) or manually audit every diff against the five protected invariants.
3. Reject any edit that corrupts scientific accuracy, removes safety rules, or replaces live observation with fabricated success; log accepted personalizations with teaching rationale.
