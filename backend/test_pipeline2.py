import re

def normalize(value):
    return re.sub(r"\s+", " ", value).strip()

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

# The actual chunk content from doc1 (truncated mid-word)
chunk_content = 'EnterpriseGenAI Document 1: This is a sample PDF document about enterprise generative AI systems. It describes the architecture, components, and capabilities of modern AI platforms built for enterpris'

print(f"Chunk content ({len(chunk_content)} chars):")
print(repr(chunk_content))
print()

# After remove_incomplete_leading_fragment (keeps because starts with uppercase)
content_after_remove = re.sub(r'^[.!?]\s*', '', chunk_content) if chunk_content[0].isupper() else chunk_content
# Actually the function just returns content as-is when first char is uppercase
content_after_remove = chunk_content  # since first char 'E' is uppercase

print(f"After remove_incomplete_leading_fragment ({len(content_after_remove)} chars):")
print(repr(content_after_remove[:200]) + "...")
print()

# Simulate the line splitting and flush_pending
# The content is one long line (no newlines in test doc)
lines = content_after_remove.splitlines()
print(f"Number of lines: {len(lines)}")

pending = ""
sentences_added = []

def add_statement_proc(value):
    sentence = normalize(value).strip(" -–—•")
    s = sentence.strip()

    # is_incomplete check
    if len(s) < 20:
        print(f"  REJECTED is_incomplete (len<20): {repr(s[:60])}")
        return
    if not s[0].isupper():
        print(f"  REJECTED is_incomplete (not uppercase): {repr(s[:60])}")
        return
    if re.search(
        r"^\s*(must be|must not be|should be|should not be|can be|could be)\b",
        s,
        re.IGNORECASE,
    ):
        print(f"  REJECTED is_incomplete (modal verb): {repr(s[:60])}")
        return
    if not re.search(r"[.!?]\s*$", s):
        print(f"  REJECTED is_incomplete (no end punctuation): {repr(s[:60])}")
        print(f"    Ends with: {repr(s[-10:])}")
        return

    lower = sentence.lower()

    excluded_full_phrases = ("test questions", "expected key facts", "purpose: test")
    phrase_matched = False
    for phrase in excluded_full_phrases:
        phrase_lower = phrase.lower().strip()
        if lower == phrase_lower or lower.startswith(phrase_lower + " "):
            phrase_matched = True
            break
    if phrase_matched:
        print(f"  REJECTED excluded_full_phrase")
        return

    if re.match(r"^(?:what|which|when|where|who|why|how)\b.*\?\s*$", sentence, re.IGNORECASE):
        print(f"  REJECTED interrogative")
        return

    headings = {"overview", "access and security", "document processing workflow"}
    heading_key = lower.rstrip(":")
    if heading_key in headings:
        print(f"  REJECTED heading")
        return

    if re.match(r"^[a-z][a-z\s]{0,30}:$", lower):
        print(f"  REJECTED heading pattern")
        return

    excluded_phrases = ("end of sample document", "try asking", "after uploading", "after processing", "expected output:")
    if any(phrase.lower() in sentence.lower() for phrase in excluded_phrases):
        print(f"  REJECTED excluded_phrase")
        return

    key = re.sub(r"[^a-z0-9]+", " ", lower).strip()
    if key and key not in set():
        # Would add to statements
        print(f"  WOULD ADD statement: {repr(s[:60])}")
    else:
        print(f"  SKIPPED duplicate/empty key: {repr(key)}")

# Process lines
for raw_line in lines:
    line = raw_line.strip()
    if not line:
        continue

    # Remove source markers
    line = re.sub(
        r"^\[Source\d+\s+-\s+Page\d+\]\s*:\s*",
        "",
        line,
        flags=re.IGNORECASE,
    ).strip()

    if not line:
        continue

    # Check heading
    heading = re.sub(r"^#+\s*", "", line).strip()
    heading_key = heading.lower().rstrip(":")
    if heading_key in {"overview", "access and security", "document processing workflow"}:
        continue

    if any(phrase in heading_key for phrase in ("end of sample document", "try asking", "after uploading", "after processing", "expected output:")):
        continue

    # Check numbered step
    numbered_match = re.match(r"^\d+[.)]\s+(.+)$", line)
    if numbered_match:
        continue

    # Check bullet
    is_bullet = bool(re.match(r"^[-*•▪◦]\s+", line))
    line = re.sub(r"^[-*•▪◦]\s*", "", line)
    line = re.sub(r"^\d+[.)]\s*", "", line).strip()
    if not line:
        continue

    if is_bullet:
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", line)
        for part in parts:
            add_statement_proc(part)
    else:
        pending = line

# After all lines, process pending
if pending:
    add_statement_proc(pending)

print(f"\n--- Analysis complete ---")
print(f"The issue: The chunk is truncated mid-sentence at a chunk boundary.")
print(f"The sentence 'It describes the architecture, components, and capabilities of modern AI platforms built for enterpis'")
print(f"gets rejected by is_incomplete() because it doesn't end with . ! ?")
print(f"Only the first sentence 'EnterpriseGenAI Document 1: This is a sample PDF document about enterprise generative AI systems.' is added,")
print(f"but it doesn't contain 'capabilities' or 'main', so general query matching finds 0 overlap.")
print(f"Result: 'The retrieved documents do not contain sufficient evidence to answer this question.'")
