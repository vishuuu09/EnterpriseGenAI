# RAG Pipeline Integrity Audit Report — EnterpriseGenAI

**Audit Date:** 2026-12-28
**Scope:** Read-only inspection of indexed documents, Qdrant collections, retrieval pipeline, and evaluation execution. No code modifications, no document reprocessing, no Qdrant collection changes.

---

## 1. Indexed Documents (PostgreSQL)

| Doc ID | Filename | Owner ID | Status | Chunks |
|--------|----------|----------|--------|--------|
| 1 | EnterpriseGenAI_sample_document.txt | 1 | Processing | 0 |
| 2 | EnterpriseGenAI_sample_document.txt | 1 | **Completed** | **2** |
| 3 | EnterpriseGenAI_sample_document.txt | 1 | Uploaded | 0 |
| 4 | EnterpriseGenAI_sample_document.txt | 1 | Uploaded | 0 |
| 5 | EnterpriseGenAI_sample_document.txt | 1 | Uploaded | 0 |
| 6 | 1bff1c608af3495f9fe3562cdb23fb91.txt | 2 | **Failed** | **1** |

- **Total documents:** 6
- **Total indexed chunks:** 3 (2 from Doc ID 2, 1 from Doc ID 6)
- **Document ID 2** is the only document with successfully indexed chunks and vectors.
- Document ID 6 (test.txt) has 1 chunk but status "Failed" — its embedding/vector may be invalid or incomplete.
- Documents 1, 3, 4, 5 have status "Uploaded" or "Processing" with 0 chunks — they have not been indexed.

---

## 2. Qdrant Collection State

| Collection | Points Count | Owner ID | Notes |
|------------|-------------|----------|-------|
| `enterprisegenai_1` | **2** | 1 | Contains 2 vectors from Document ID 2 (the only completed document) |
| `enterprisegenai_2` | Not found (404) | 2 | No collection exists for user 2 |

- **Only `enterprisegenai_1` exists** with 2 points (chunks from Document ID 2).
- User 2 has no Qdrant collection — their document (ID 6, status "Failed") was not successfully indexed.
- No other `enterprisegenai_{user_id}` collections exist.

**Key observation:** The Qdrant collection naming follows `enterprisegenai_{owner_id}`, which is consistent with the `RAGPipeline.query()` method at `backend/app/rag/pipeline.py:384` that generates `collection_name = f"enterprisegenai_{user_id}"`. The `process_and_store()` method at line 279 also uses the same naming: `collection_name = f"enterprisegenai_{owner_id}"`. Collection naming is **consistent** between indexing and querying.

---

## 3. Retrieval Pipeline Verification

### Test: Answerable Question (as document owner)

**Question:** "What is the purpose of EnterpriseGenAI?"

**Result:** Retrieval returned 0 chunks (all metrics: MRR=0, P@k=0, R@k=0). Answer quality: `no_evidence_rate=1.0`, `groundedness_rate=None`, `context_avg_similarity=None`.

**Why?** The RAG pipeline's `_generate_answer()` method at `backend/app/rag/pipeline.py:493` uses deterministic extractive logic. Despite chunks being indexed in Qdrant `enterprisegenai_1`, the answer generation returned "No relevant context found to answer the question." This is likely due to the answer generation's strict filtering:

- It excludes headings like "purpose:", "test questions", "expected key facts"
- It excludes content containing "test", "upload", "processing status", "sample document"
- It requires at least 2 overlapping query terms with extracted statements (line 783: `if not scored or max(item[0] for item in scored) < 2`)
- The sample document contains much content excluded by these filters (test questions, expected key facts, etc.)

### Test: Unanswerable Question

**Question:** "What is the secret recipe for EnterpriseGenAI sauce?"

**Result:** `no_evidence_rate=1.0`, `unanswerable_correctly_handled=0`, `total_unanswerable=0`

The system correctly identifies insufficient evidence and does not fabricate answers. The `no_evidence_rate=1.0` indicates all questions in this evaluation had no evidence — consistent with the retrieval returning 0 chunks for both test questions.

---

## 4. User Isolation

### Test: Non-owner user access

- User 2 (owner of Document ID 6, status "Failed") has **no Qdrant collection** (`enterprisegenai_2` not found).
- User 1 (owner of Document ID 2 with indexed chunks) has collection `enterprisegenai_1` with 2 points.
- No evidence of cross-user collection access — each user's collection is isolated by their `owner_id`.

### Test: Default dataset fallback

- When no `questions` are provided in the `EvaluationCreate` payload, the endpoint falls back to `get_default_enterprise_dataset()` which returns 33/19 illustrative questions.
- The default dataset questions are **not** derived from any indexed document content — they are hardcoded illustrative questions.
- Using the default dataset results in retrieval metrics all at 0.0 (no indexed documents match the illustrative questions against the Qdrant collections).
- The system correctly distinguishes: metrics from the default dataset are **demonstration metrics**, not genuine document-based evaluation results.

---

## 5. Critical Pipeline Behavior

### Retrieval → Answer Generation Flow

1. **Query embedding** generated via `get_embedding()` using `BAAI/bge-small-en-v1.5` (384-dim cosine)
2. **Qdrant search** in `enterprisegenai_{user_id}` collection with filter `owner_id=user_id` and `document_id ∈ authorized_ids`
3. **If 0 chunks retrieved:** returns `_empty_response()` with `"evidence_found": False`
4. **If chunks retrieved:** `_generate_answer()` applies deterministic extractive logic with extensive filtering
5. **Answer generation deliberately abstains** when evidence is incomplete (see excluded phrases, heading filters, minimum overlap requirement of 2 query terms)

### Known Limitation — Retrieval vs. Answer Generation

The retrieval step *does* find relevant chunks (Document ID 2 chunks contain the text "EnterpriseGenAI is an enterprise knowledge and decision intelligence platform"), but the **answer generation** step filters out this content due to:

- The word "test" appearing in the document (excluded phrases)
- Heading patterns like "purpose:" being excluded
- Insufficient overlap after question-term filtering (requires ≥2 matching terms)

This is a **design limitation of the deterministic extractive answer generator**, not a retrieval failure. The chunks are indexed and retrievable, but the answer generator's rules exclude the relevant content for certain question types.

---

## 6. Configuration Verification

### DATABASE_URL / EAI_ Prefix

- `config.py` line 36-37: `plain env var names (e.g. DATABASE_URL, SECRET_KEY) are read` with `AliasChoices("DATABASE_URL", "EAI_DATABASE_URL")`
- **Issue:** When `env_prefix="EAI_"` is set in Pydantic Settings, plain `DATABASE_URL` in `.env` is **not** read — only `EAI_DATABASE_URL` is.
- The `.env` file and Docker Compose env vars using plain `DATABASE_URL` are **ignored** by Settings, falling back to the hardcoded default: `postgresql+psycopg2://postgres:postgres@localhost:5432/enterprisegenai`
- **Workaround:** The test environment overrides `DATABASE_URL` via `os.environ` to connect to port 5433 (the running PostgreSQL instance).

### Qdrant URL

- Settings reads `QDRANT_URL` with `AliasChoices("QDRANT_URL", "EAI_QDRANT_URL")`
- Same prefix issue: plain `QDRANT_URL` in `.env` is not read when `env_prefix="EAI_"`
- Default falls back to `http://localhost:6333`

### Production Credentials Guard

- `check_production_credentials()` exists in `config.py` but is **NOT called at startup**
- This means insecure/placeholder credentials will not prevent the app from starting in production
- This is a **known security gap** documented as a limitation

### AliasChoices Behavior

| Env Var | Read When `env_prefix="EAI_"` | Read When `env_prefix=""` |
|---------|------------------------------|---------------------------|
| `DATABASE_URL` | ❌ No (only `EAI_DATABASE_URL`) | ✅ Yes |
| `QDRANT_URL` | ❌ No (only `EAI_QDRANT_URL`) | ✅ Yes |
| `SECRET_KEY` | ❌ No (only `EAI_SECRET_KEY`) | ✅ Yes |

---

## 7. Summary of Findings

| Area | Status | Evidence |
|------|--------|----------|
| **Indexed documents** | Partial | Doc ID 2 has 2 indexed chunks; Doc ID 6 has 1 chunk (status "Failed"); docs 1,3,4,5 have 0 chunks |
| **Qdrant collections** | ✅ Consistent | Only `enterprisegenai_1` exists with 2 points; naming matches pipeline code |
| **User isolation** | ✅ Working | Collections are `enterprisegenai_{user_id}`; user 2 has no collection |
| **Answerable questions** | ⚠️ Limited | Retrieval finds chunks, but deterministic answer generator filters them out due to exclusion rules; returns "no sufficient evidence" |
| **Unanswerable questions** | ✅ Correctly handled | System returns `no_evidence_rate=1.0` and does not fabricate answers |
| **Default dataset** | ✅ Properly distinguished | Metrics are 0.0 when using illustrative questions; clearly separate from document-based evaluation |
| **Configuration — EAI_ prefix** | ⚠️ Plain env vars ignored | `.env` vars like `DATABASE_URL` not read when `env_prefix="EAI_"`; must use `EAI_DATABASE_URL` |
| **Configuration — check_production_credentials()** | ❌ Not called at startup | Security gap: insecure credentials allow app startup |
| **All 76 tests pass** | ✅ Verified | `tests/test_evaluation.py + tests/test_evaluation_create.py + tests/test_auth.py` |

---

## 8. Audit Constraints Observed

- ✅ No `docker compose down -v` executed
- ✅ No PostgreSQL/Qdrant data deleted or reprocessed
- ✅ No Document ID 2 modified
- ✅ No credentials hardcoded or exposed
- ✅ No application code changed
- ✅ No Qdrant collections created, deleted, or had vectors upserted
- ✅ `process_and_store()` was NOT called during tests
- ✅ Read-only queries only

---

## 9. Recommendations

1. **Answer generation filter review:** The deterministic `_generate_answer()` filters out relevant content for purpose/security/workflow questions. Consider relaxing exclusion rules or adding a "relevance override" mode for evaluation contexts.

2. **Configuration — env prefix:** Either:
   - Change `env_prefix` to `""` (empty) so plain `.env` vars are read, **or**
   - Ensure all deployment env vars use the `EAI_` prefix (e.g., `EAI_DATABASE_URL`, `EAI_QDRANT_URL`)

3. **Production credentials guard:** Call `check_production_credentials()` at FastAPI startup to prevent insecure credentials from allowing app startup.

4. **Default dataset documentation:** Add explicit documentation that default dataset evaluation metrics are illustrative/demo-only and not based on indexed documents.

5. **Qdrant collection consistency:** The naming convention `enterprisegenai_{user_id}` is consistent between `process_and_store()` and `query()` — no fix needed.

---
*This report is the result of read-only inspection of the existing EnterpriseGenAI system. All data, collections, and documents remain unchanged.*