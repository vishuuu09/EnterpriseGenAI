import re

def extract_text_from_txt(file_path):
    with open(file_path, 'r', encoding='utf-8-sig') as file:
        text = file.read()
    lines = text.splitlines()
    page_count = max(1, (len(lines) + 49) // 50)
    return text, page_count

def clean_text(text):
    if not text:
        return ""
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()

def chunk_text(text, chunk_size=500, chunk_overlap=50):
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be non-negative and smaller than chunk_size.")
    if not text or not text.strip():
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start + chunk_size // 2:
                end = boundary
        c = text[start:end].strip()
        if c:
            chunks.append({
                "text": c,
                "start": start,
                "end": end,
            })
        if end >= len(text):
            break
        next_start = end - chunk_overlap
        if next_start <= start:
            raise RuntimeError("Chunking did not advance.")
        start = next_start
    return chunks

# Read doc1
with open('test_docs/doc1.txt', 'r') as f:
    raw = f.read()

cleaned = clean_text(raw)
print(f'Cleaned text ({len(cleaned)} chars): {repr(cleaned)}')
print()

chunks = chunk_text(cleaned, chunk_size=500, chunk_overlap=50)
print(f'Number of chunks: {len(chunks)}')
for i, chunk in enumerate(chunks):
    print(f'Chunk {i}: len={len(chunk["text"])} | {repr(chunk["text"][:200])}')
