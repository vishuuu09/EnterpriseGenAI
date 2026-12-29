## Root Cause Analysis: Capabilities Question Returns Insufficient Evidence

### Issue
The question "What are the main capabilities of EnterpriseGenAI?" returns "The retrieved documents do not contain sufficient evidence to answer this question." despite retrieving chunks with high similarity scores (0.728, 0.682, 0.573).

### Pipeline Tracing

**1. Question Routing**
- "What are the main capabilities of EnterpriseGenAI?" does NOT match the platform description route (`\bwhat is\b` requires "is" not "are")
- Does NOT match security, purpose, or format routes
- Falls through to **general query matching** (lines 1179-1240)

**2. Stop Word Removal**
- Question: "what are the main capabilities of enterprisegenai?"
- After removing stop words: `{"main", "capabilities"}` ("what", "are", "the", "of", "enterprisegenai" all removed)

**3. Chunk Retrieval & Content**
- Document 1 (the overview/intro doc) is chunked into one chunk of 329 characters
- Due to character-based chunking, the chunk ends mid-word: `"...built for enterpris"` (truncated from "enterprise")
- Full chunk content stored: `EnterpriseGenAI Document 1: This is a sample PDF document about enterprise generative AI systems. It describes the architecture, components, and capabilities of modern AI platforms built for enterpris`

**4. `remove_incomplete_leading_fragment()` (lines 648-673)**
- Content starts with uppercase "EnterpriseGenAI"
- Function returns content as-is (no truncation removed), because "If the first character is uppercase, the sentence likely starts mid-sentence at a chunk boundary but is still complete. Keep it."
- This is the first point where evidence is preserved but contains a truncated trailing sentence

**5. `is_incomplete()` (lines 675-706)**
- The chunk content is processed line-by-line through `add_statement()`
- First sentence: "EnterpriseGenAI Document 1: This is a sample PDF document about enterprise generative AI systems." — ENDS WITH PERIOD → passes `is_incomplete()`, added as statement
- Second sentence: "It describes the architecture, components, and capabilities of modern AI platforms built for enterpris" — NO ENDING PUNCTUATION → **REJECTED by `is_incomplete()` at line 703**

**6. Statement Extraction Result**
- Only ONE statement kept: `"EnterpriseGenAI Document 1: This is a sample PDF document about enterprise generative AI systems."`
- This sentence contains: enterprise, generative, ai, systems (after stop word removal)
- Does NOT contain "main" or "capabilities"

**7. General Query Matching (lines 1179-1240)**
- Query words after stop removal: `{"main", "capabilities"}`
- Statement words after stop removal: `{"enterprise", "generative", "ai", "systems"}`
- Intersection: **empty set** → `max(item[0] for item in scored) = 0`
- Threshold check: `0 < 2` → **abstention**
- Returns: `"The retrieved documents do not contain sufficient evidence to answer this question."`

### Exact Point Where Evidence Is Lost
**`is_incomplete()` at line 703** — the sentence-ending punctuation check:
```python
if not re.search(r"[.!?]\s*$", sentence):
    return True
```
This correctly identifies truncated sentences but rejects the second sentence "It describes the architecture, components, and capabilities of modern AI platforms built for enterpris" because it ends at a chunk boundary without final punctuation. The word "capabilities" resides in this rejected sentence.

### Root Cause
The chunking creates a boundary that splits a sentence mid-word. The `remove_incomplete_leading_fragment()` function preserves content starting with uppercase (treating it as a complete leading sentence), but the trailing sentence that contains "capabilities" is then rejected by `is_incomplete()`'s punctuation check because it lacks final . ! ? punctuation at the chunk boundary.

### Minimal Proposed Fix (without implementing)
The `remove_incomplete_leading_fragment()` function should also handle truncated **trailing** fragments, not just leading ones. When content starts with uppercase and contains multiple sentences, the function should strip trailing fragments that don't end with sentence-ending punctuation.

Specifically, modify `remove_incomplete_leading_fragment()` to:
1. After confirming the content starts with uppercase (line 660-661), also check if the content has multiple sentence-like segments
2. Identify and remove any trailing segment that doesn't end with `.!?` — these are chunk-boundary truncations
3. Return the cleaned content containing only complete sentences

This would allow "It describes the architecture, components, and capabilities of modern AI platforms built for enterprise use." (the complete second sentence) to be preserved while still rejecting truly truncated fragments like "EnterpriseGenAI is an enterp".

### Test Cases to Prevent Regression
1. **Capability question with truncated chunks**: Question "What are the main capabilities of EnterpriseGenAI?" should return capability evidence when retrieved chunks contain "capabilities" even if chunk boundary splits sentences
2. **Security question regression**: Security questions like "What security precautions should be taken?" should still work (modal verb filtering already fixed)
3. **Truncated fragment rejection**: Truly truncated fragments like "EnterpriseGenAI is an enterp" should still be rejected
4. **Overview content preservation**: Platform description content about EnterpriseGenAI capabilities should not be filtered out
5. **Mixed boundary cases**: Content where some sentences cross chunk boundaries and some don't should handle both correctly
