# Root Cause Analysis: Capabilities Question False Abstention

**Date:** 2026-12-29

## Problem Summary

**Question:** "What are the main capabilities of EnterpriseGenAI?"

**Actual Answer:** "The retrieved documents do not contain sufficient evidence to answer this question."

**Expected:** Should find capabilities evidence from retrieved chunks.

---

## Root Cause: Sentence Splitting Across Chunk Boundaries

### The Problem

When a document exceeds `chunk_size` (1000 chars), the `chunk_text()` function splits it into multiple chunks at character boundaries, **not** at sentence boundaries. Sentences that span chunk boundaries are truncated:

- **Chunk 0** ends mid-sentence (no `.!?` ending at chunk boundary)
- **Chunk 1** continues the sentence mid-way (starts lowercase/mid-sentence)
- Neither chunk individually passes the `is_incomplete()` check
- Even when both chunks are retrieved, they are processed independently and both rejected

### Demonstration: Document Split into 8 Chunks

A 5900-character document was split into 8 chunks (chunk_size=1000, overlap=200). The results demonstrate the problem:

| Chunk | Length | Has 'capabilities' | Ends .!? | is_incomplete() |
|-------|--------|-------------------|----------|-----------------|
| 0     | 993    | True              | False    | **True** (REJECTED) |
| 1     | 998    | True              | False    | **True** (REJECTED) |
| 2     | 995    | True              | False    | **True** (REJECTED) |
| 3     | 997    | True              | False    | **True** (REJECTED) |
| 4     | 996    | True              | False    | **True** (REJECTED) |
| 5     | 998    | True              | False    | **True** (REJECTED) |
| 6     | 995    | True              | False    | **True** (REJECTED) |
| 7     | 327    | True              | True     | **False** (ACCEPTED) |

Only the **last chunk** (chunk 7) ends with `.!?` and passes the check. All earlier chunks are rejected despite containing the word "capabilities."

### Exact Failure Path

1. **Retrieval:** Vector search returns chunks with high similarity (e.g., 0.728, 0.682, 0.573) that all contain "capabilities"

2. **Independent Processing:** Each chunk is processed independently through `add_statement()` → `remove_incomplete_leading_fragment()` → `is_incomplete()`

3. **`remove_incomplete_leading_fragment()`** behavior:
   - Chunk 0 starts with uppercase → kept as-is
   - Chunk 1 starts with lowercase (mid-sentence continuation) → kept as-is
   - Neither function removes content since both start "validly"

4. **`is_incomplete()` check (line 703):**
   - Condition: `not re.search(r"[.!?]\s*$", sentence)`
   - Chunk 0: `"EnterpriseGenAI is an enterprise AI platform with capabilities for advanced RAG "` → **No `.!?` ending → REJECTED**
   - Chunk 1: `"ines and vector storage systems. EnterpriseGenAI is an enterprise AI platform wi"` → **No `.!?` ending → REJECTED**

5. **Result:** Both chunks rejected → no statements extracted → "The retrieved documents do not contain sufficient evidence..."

6. **Even when both chunks are retrieved together**, they are still processed independently and both rejected.

### Why This Happens

- `chunk_text()` splits at character boundaries, not sentence boundaries
- The pipeline's filtering logic was designed to handle:
  - Truncated fragments at the start of a document
  - Lowercase fragments indicating chunk boundaries
  - **But NOT sentences that span multiple chunks**
- `is_incomplete()` was fixed twice before:
  1. Modal verb regex anchoring (resolved Test 2/security)
  2. Punctuation ending check (resolved Test 4/truncated fragments)
- **Fix #2 only handles a single chunk's truncated start**, not sentences spanning multiple chunks

### Minimal Non-Destructive Solution

**Constraints (per user):**
- Do not simply remove the punctuation check
- Do not accept incomplete sentences as evidence
- Do not modify code, documents, databases, Qdrant indexes
- Preserve existing abstention behavior for genuinely insufficient evidence

**Recommended Approach: Cross-chunk evidence aggregation**

Since the pipeline already retrieves `top_k` chunks, the minimal fix is to modify the context construction or `add_statement()` function to recognize when consecutive chunks from the same document contain complementary sentence fragments, and combine them before applying `is_incomplete()`.

**Specifically:**
1. When processing retrieved chunks, track `chunk_index` order
2. For consecutive chunks from the same document, attempt to join sentence fragments across the boundary
3. Apply `is_incomplete()` to the combined text, not individual chunks
4. If combined text passes, extract statements from the combined text while preserving source attribution

**This preserves:**
- The punctuation check (not removed)
- Abstention when evidence is genuinely insufficient
- Source attribution (which chunk each fact came from)
- Existing Qdrant data and indexes
- All existing test cases

### Regression Tests Needed

1. **Capability questions:** "What are the main capabilities of EnterpriseGenAI?" — should find capabilities evidence
2. **Security questions:** should still require modal verbs
3. **Genuinely unsupported questions:** should still abstain
4. **Workflow/steps questions:** should still extract 6 steps
5. **Platform description questions:** should still find "EnterpriseGenAI is..."
6. **Purpose/objective questions:** should still find purpose statements
