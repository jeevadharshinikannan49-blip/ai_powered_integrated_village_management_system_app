from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import NearestNeighbors


SUGGESTED_ACTIONS = {
    "water": "Inspect the affected water line, isolate leaks, and schedule a repair with the water-supply team.",
    "roads": "Inspect the damaged stretch, record its length and severity, and schedule patching or resurfacing.",
    "sanitation": "Arrange a site inspection, clear the affected area, and set a recurring waste-collection check.",
    "health": "Refer the concern to the nearest primary health centre and arrange a follow-up visit.",
    "electricity": "Send the location and fault details to the electricity board and verify restoration.",
    "education": "Refer the issue to the school or education officer and track the required repair or service.",
}
DEFAULT_ACTION = (
    "Verify the report on site, identify the responsible department, and record "
    "a dated follow-up action."
)


def find_related_problems(problems, similarity_threshold=0.28):
    """Compare complaint text locally with character n-gram TF-IDF."""
    if len(problems) < 2:
        return {problem["id"]: [] for problem in problems}

    documents = [
        " ".join(
            str(problem.get(field, "") or "")
            for field in ("title", "description")
        )
        for problem in problems
    ]
    if not any(len(document.strip()) >= 3 for document in documents):
        return {problem["id"]: [] for problem in problems}
    vectors = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), lowercase=True, min_df=1
    ).fit_transform(documents)
    neighbor_count = min(len(problems), 6)
    neighbors = NearestNeighbors(
        n_neighbors=neighbor_count, metric="cosine", algorithm="brute"
    ).fit(vectors)
    distances, indices = neighbors.kneighbors(vectors)

    related = {}
    for index, problem in enumerate(problems):
        matches = []
        for distance, other_index in zip(distances[index], indices[index]):
            other_index = int(other_index)
            other = problems[other_index]
            score = 1 - float(distance)
            if other_index != index and score >= similarity_threshold:
                matches.append(
                    {
                        "id": other["id"],
                        "title": other["title"],
                        "village": other["village"],
                        "similarity": round(score, 3),
                    }
                )
        related[problem["id"]] = matches
    return related


def recommend_action(problem):
    category = str(problem.get("category", "")).strip().lower()
    return SUGGESTED_ACTIONS.get(category, DEFAULT_ACTION)
