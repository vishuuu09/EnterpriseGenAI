import re
import sys
import math

def normalize(value):
    return re.sub(r"\s+", " ", value).strip()

# The is_incomplete function from pipeline.py
def is_incomplete(sentence):
    sentence = sentence.strip()

    if len(sentence) < 20:
        return True

    if not sentence[0].isupper():
        return True

    # Modal verb check
    if re.search(
        r"^\s*(must be|must not be|should be|should not be|"
        r"can be|could be)\b",
        sentence,
        re.IGNORECASE,
    ):
        return True

    # Punctuation check - sentence must end with . ! ?
    if not re.search(r"[.!?]\s*$", sentence):
        return True

    return False

# The remove_incomplete_leading_fragment function
def remove_incomplete_leading_fragment(content):
    content = content.strip()

    if not content:
        return ""

    # If the first character is uppercase, the sentence likely starts
    # mid-sentence at a chunk boundary but is still complete. Keep it.
    if content[0].isupper():
        return content

    # Only trim if the first character is lowercase
    boundary = re.search(
        r'[.!?](?:["\')\]]*)\s+',
        content,
    )

    if boundary:
        return content[boundary.end():].lstrip()

    return content

# excluded phrases
excluded_phrases = (
    "end of sample document",
    "try asking",
    "after uploading",
    "after processing",
    "expected output:",
)

# excluded full phrases
excluded_full_phrases = (
    "test questions",
    "expected key facts",
    "purpose: test",
)

# headings
headings = {
    "overview",
    "access and security",
    "document processing workflow",
}

# Test with the actual chunk content from doc1
chunk_content = 'EnterpriseGenAI Document 1: This is a sample PDF document about enterprise generative AI systems. It describes the architecture, components, and capabilities of modern AI platforms built for enterprise use. The document covers topics like RAG pipelines, vector storage, document ingestion, and human-in-the-loop approval systems.'

print(f"Full chunk content ({len(chunk_content)} chars):")
print(repr(chunk_content))
print()

# Step 1: remove_incomplete_leading_fragment
content_after_remove = remove_incomplete_leading_fragment(chunk_content)
print(f"After remove_incomplete_leading_fragment ({len(content_after_remove)} chars):")
print(repr(content_after_remove[:200]))
print()

# Now simulate the add_statement processing directly
# (no nested functions with nonlocal to avoid confusion)
statements = []
numbered_steps = []
seen = set()

# Process lines from the content
content = content_after_remove

# Simulate line-by-line processing
lines = content.splitlines()

pending = ""

def add_statement_proc(value):
    """Direct version of add_statement without nested functions."""
    sentence = normalize(value).strip(" -–—•")

    # is_incomplete check
    s = sentence.strip()
    if len(s) < 20:
        print(f"  REJECTED is_incomplete (len<20): {repr(sentence[:80])}")
        return False
    if not s[0].isupper():
        print(f"  REJECTED is_incomplete (not uppercase): {repr(sentence[:80])}")
        return False
    if re.search(
        r"^\s*(must be|must not be|should be|should not be|"
        r"can be|could be)\b",
        s,
        re.IGNORECASE,
    ):
        print(f"  REJECTED is_incomplete (modal verb): {repr(sentence[:80])}")
        return False
    if not re.search(r"[.!?]\s*$", s):
        print(f"  REJECTED is_incomplete (no punctuation): {repr(sentence[:80])}")
        return False

    lower = sentence.lower()

    # Skip excluded full phrases
    phrase_matched = False
    for phrase in excluded_full_phrases:
        phrase_lower = phrase.lower().strip()
        if lower == phrase_lower or lower.startswith(phrase_lower + " "):
            phrase_matched = True
            break

    if phrase_matched:
        print(f"  REJECTED excluded_full_phrase: {repr(phrase)}")
        return False

    # Skip interrogative sentences
    if re.match(
        r"^(?:what|which|when|where|who|why|how)\b.*\?\s*$",
        sentence,
        re.IGNORECASE,
    ):
        print(f"  REJECTED interrogative: {repr(sentence[:80])}")
        return False

    # Skip headings
    heading_key = lower.rstrip(":")
    if heading_key in headings:
        print(f"  REJECTED heading: {repr(sentence[:80])}")
        return False

    # Skip pure heading-like patterns
    if re.match(r"^[a-z][a-z\s]{0,30}:$", lower):
        print(f"  REJECTED heading pattern: {repr(sentence[:80])}")
        return False

    key = re.sub(r"[^a-z0-9]+", " ", lower).strip()

    if key and key not in seen:
        seen.add(key)
        statements.append(sentence)
        return True
    else:
        print(f"  SKIPPED duplicate: {repr(sentence[:80])}")
        return False

# Process lines
for raw_line in lines:
    line = raw_line.strip()

    if not line:
        continue

    # Remove source markers
    line = re.sub(
        r"^\[Source\s+\d+\s+-\s+Page\s+[^]]+\]\s*:\s*",
        "",
        line,
        flags=re.IGNORECASE,
    ).strip()

    if not line:
        continue

    # Check for heading
    heading = re.sub(r"^#+\s*", "", line).strip()
    heading_key = heading.lower().rstrip(":")

    if heading_key in headings:
        continue

    if any(
        phrase in heading_key
        for phrase in excluded_phrases
    ):
        continue

    # Check for numbered step
    numbered_match = re.match(r"^\d+[.)]\s+(.+)$", line)

    if numbered_match:
        step_text = normalize(numbered_match.group(1))
        s = step_text.strip()
        if (
            len(s) >= 20
            and s[0].isupper()
            and not re.search(r"^\s*(must be|must not be|should be|should not be|can be|could be)\b", s, re.IGNORECASE)
            and re.search(r"[.!?]\s*$", s)
            and not any(phrase in s.lower() for phrase in excluded_phrases)
            and step_text not in numbered_steps
        ):
            numbered_steps.append(step_text)
        continue

    # Check for bullet
    is_bullet = bool(
        re.match(r"^[-*•▪◦]\s+", line)
    )

    line = re.sub(r"^[-*•▪◦]\s*", "", line)
    line = re.sub(r"^\d+[.)]\s*", "", line).strip()

    if not line:
        continue

    if is_bullet:
        # Split bullet by sentence boundaries
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", line)
        for part in parts:
            add_statement_proc(part)
    else:
        pending = line

# After all lines, we need to handle pending
# In the real pipeline, flush_pending is called after all lines
# Let's just process pending as a single statement for now
if pending:
    add_statement_proc(pending)

print(f"\nFinal statements ({len(statements)}):")
for i, s in enumerate(statements):
    print(f"  {i+1}: {repr(s[:120])}")

print(f"\nFinal numbered_steps ({len(numbered_steps)}):")
for i, s in enumerate(numbered_steps):
    print(f"  {i+1}: {repr(s)}")
