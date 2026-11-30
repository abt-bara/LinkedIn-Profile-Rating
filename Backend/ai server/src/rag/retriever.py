"""
RAG Retriever
Semantic search over the LinkedIn evaluation knowledge base.
"""
from .kb_builder import get_collection

# Singleton — load collection once per process
_collection = None

def _get_collection():
    global _collection
    if _collection is None:
        _collection = get_collection()
    return _collection


def retrieve(query: str, n_results: int = 5) -> list[dict]:
    """
    Retrieve the most relevant KB chunks for a given query.
    
    Args:
        query: Natural language question or topic
        n_results: Number of chunks to return
    
    Returns:
        List of {text, source, section, distance} dicts
    """
    collection = _get_collection()
    results = collection.query(
        query_texts=[query],
        n_results=n_results,
        include=["documents", "metadatas", "distances"],
    )

    chunks = []
    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        chunks.append({
            "text": doc,
            "source": meta.get("source", ""),
            "section": meta.get("section", ""),
            "relevance": round(1 - dist, 3),  # Convert cosine distance to similarity
        })

    return chunks


def retrieve_for_section(section_name: str, n_results: int = 4) -> list[dict]:
    """
    Retrieve KB chunks specifically for a named profile section.
    E.g., retrieve_for_section("headline") gets headline best practices.
    """
    section_queries = {
        "photo": "profile photo professional headshot requirements LinkedIn",
        "cover": "banner cover image LinkedIn professional what to put",
        "headline": "headline title LinkedIn optimization keywords formula 50 characters",
        "about": "about summary bio LinkedIn keywords job description optimization",
        "experience": "experience bullet points action verbs quantified results LinkedIn",
        "education": "education section LinkedIn student coursework certifications",
        "certifications": "certifications licenses professional exam LinkedIn value",
        "projects": "projects portfolio LinkedIn student personal projects",
        "skills": "skills endorsements recommendations top 10 LinkedIn ordering",
        "recommendations": "recommendations LinkedIn ask manager professor colleague",
        "activity": "posts comments activity LinkedIn professional content strategy",
        "coherence": "profile consistency coherence career objective alignment",
    }
    query = section_queries.get(section_name.lower(), section_name)
    return retrieve(query, n_results=n_results)


def build_context_for_evaluation(profile: dict, objective: dict) -> str:
    """
    Build a comprehensive RAG context string for the LLM evaluator.
    
    Args:
        profile: Parsed profile dict (from pdf_parser)
        objective: User's stated goal (position_type, domain, level)
    
    Returns:
        Formatted context string to inject into LLM prompt
    """
    # Determine which sections to focus on
    queries = [
        f"LinkedIn profile evaluation for {objective.get('domain', 'IT')} {objective.get('position_type', 'internship')}",
        f"LinkedIn headline optimization {objective.get('domain', '')} student",
        "LinkedIn scoring framework checklist professional",
        f"LinkedIn profile student {objective.get('level', 'Master')} internship best practices",
        "LinkedIn endorsements recommendations skills ordering",
    ]

    all_chunks = []
    seen_texts = set()

    for query in queries:
        chunks = retrieve(query, n_results=3)
        for chunk in chunks:
            if chunk["text"] not in seen_texts:
                all_chunks.append(chunk)
                seen_texts.add(chunk["text"])

    # Format context — cap at 8 chunks (~3000 tokens) so local LLMs don't overflow
    context_parts = ["=== LINKEDIN EVALUATION KNOWLEDGE BASE ===\n"]
    for chunk in all_chunks[:8]:
        context_parts.append(
            f"--- [{chunk['source']} | {chunk['section']}] (relevance: {chunk['relevance']}) ---\n"
            f"{chunk['text']}\n"
        )

    return "\n".join(context_parts)


if __name__ == "__main__":
    # Test retrieval
    results = retrieve("headline formula keywords LinkedIn student", n_results=3)
    for r in results:
        print(f"\n[{r['source']} | relevance: {r['relevance']}]")
        print(r["text"][:300])
        print("...")
