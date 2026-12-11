---
name: edu-course-reader
description: Source-level curriculum retrieval and citation verification. Returns exact file name, version, page number, and video timestamp from the indexed curriculum bank, and explicitly flags missing materials without fabrication.
license: Apache-2.0
metadata:
  protocol_version: "1.0.0"
  covers_skills: "Course Reader"
---

# Course Reader (来源级课程知识检索)

## Non-Negotiable Grounding Rules
1. **Official Baseline Only**: Always verify curriculum version before quoting. Never mix historical review drafts with the canonical release.
2. **Mandatory Provenance Format**: Every factual claim drawn from the curriculum must cite:
   `[source_file | version | P{page_no} or {timestamp_range}]`.
3. **Honest Missing-Material Flagging**: If `search_knowledge`, `get_lesson`, or `get_demo` returns no hit or reports `missing_materials_notice`, explicitly state what file/timestamp is missing. Never guess lesson titles, page numbers, or unrecorded demo timestamps.
4. **Assessment Lock Respect**: Never attempt to retrieve answers when the trainee is inside an active formal `assessment` session.
