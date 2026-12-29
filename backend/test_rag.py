"""Simple RAG pipeline test with reranking."""
import sys
import os
import csv
import tempfile

sys.path.insert(0, r'.')
base_dir = r'C:\Users\91918\EnterpriseGenAI\backend'

from app.ingestion import extract_text, clean_text


def test_text_extraction():
    """Test text extraction from different file formats."""
    print("=== Test 1: Text Extraction ===")

    # Test TXT
    text, pages = extract_text("test_docs/doc1.txt", "txt")
    print(f"TXT extracted: {len(text)} chars, {pages} pages")

    text, pages = extract_text("test_docs/doc2.txt", "txt")
    print(f"TXT extracted: {len(text)} chars, {pages} pages")

    # Test CSV
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
        writer = csv.writer(f)
        writer.writerow(['id', 'name', 'category'])
        writer.writerow(['1', 'Alice', 'technology'])
        writer.writerow(['2', 'Bob', 'technology'])
        writer.writerow(['3', 'Charlie', 'finance'])
        writer.writerow(['4', 'Diana', 'finance'])
        writer.writerow(['5', 'Eve', 'technology'])
        csv_path = f.name

    text, pages = extract_text(csv_path, "csv")
    print(f"CSV extracted: {len(text)} chars, {pages} pages")
    os.unlink(csv_path)


def test_clean_text():
    """Test text cleaning."""
    print("\n=== Test 2: Text Cleaning ===")

    dirty = "  This   has  multiple   spaces  and\n\nextra newlines  "
    clean = clean_text(dirty)
    print(f"Dirty: '{dirty}'")
    print(f"Clean: '{clean}'")


def test_reranking():
    """Test reranking concept - reordering search results by relevance."""
    print("\n=== Test 3: Reranking ===")

    # Simulate search results with scores
    results = [
        {"content": "The cat sat on the mat.", "score": 0.3},
        {"content": "A dog runs in the park.", "score": 0.9},
        {"content": "The cat chased the mouse.", "score": 0.5},
    ]

    print(f"Original {len(results)} results:")
    for i, r in enumerate(results):
        print(f"  {i+1}. Score: {r['score']:.2f} - {r['content'][:50]}...")

    # Simple reranking: sort by score descending
    reranked = sorted(results, key=lambda x: x['score'], reverse=True)

    print(f"\nReranked {len(reranked)} results (by score desc):")
    for i, r in enumerate(reranked):
        print(f"  {i+1}. Score: {r['score']:.2f} - {r['content'][:50]}...")

    # Verify reranking changed the order
    assert reranked[0]['content'] == "A dog runs in the park.", "Top result should have highest score"
    print("\n✓ Reranking successfully reordered results")


def main():
    test_text_extraction()
    test_clean_text()
    test_reranking()


if __name__ == "__main__":
    main()
