import json
import logging
import os
from http.client import HTTPException
from urllib.request import Request, urlopen

from backend.ai.priority_ranking import rank_problems
from backend.ai.problem_detection import find_related_problems, recommend_action


logger = logging.getLogger(__name__)
MAX_CHAT_REPORTS = 100


def _is_tamil(text):
    return "tamil" in text.lower() or any("\u0b80" <= char <= "\u0bff" for char in text)


def _priority_summary(problems):
    ranked = rank_problems(problems)
    high_count = sum(problem["priority"] == "High" for problem in ranked)
    return ranked, high_count


def _connectivity_answer(problems):
    road_reports = [problem for problem in problems if problem["category"] == "roads"]
    water_reports = [problem for problem in problems if problem["category"] == "water"]
    if not road_reports or not water_reports:
        return (
            f"There are {len(road_reports)} road reports and {len(water_reports)} water reports. "
            "Both categories need reports before cross-category connections can be checked."
        )

    related = find_related_problems(problems)
    by_id = {problem["id"]: problem for problem in problems}
    pairs = set()
    for problem in road_reports + water_reports:
        for match in related.get(problem["id"], []):
            other = by_id[match["id"]]
            if {problem["category"], other["category"]} == {"roads", "water"}:
                pairs.add(tuple(sorted((problem["id"], other["id"]))))

    if not pairs:
        return (
            f"Found {len(road_reports)} road reports and {len(water_reports)} water reports, "
            "but no strong text-similarity links between the two categories. "
            "That does not rule out a physical connection; review the locations on site."
        )

    lines = ["Possible road/water links based on report text:"]
    for first_id, second_id in sorted(pairs):
        first, second = by_id[first_id], by_id[second_id]
        score = next(
            match["similarity"]
            for match in related[first_id]
            if match["id"] == second_id
        )
        lines.append(
            f"- #{first_id} {first['title']} ({first['village']}) ↔ "
            f"#{second_id} {second['title']} ({second['village']}); "
            f"{round(score * 100)}% text similarity."
        )
    return "\n".join(lines)


def local_chat_answer(message, problems):
    text = (message or "").strip().lower()
    if not problems:
        if _is_tamil(text):
            return "MySQL-ல் தற்போது கிராமப் பிரச்சினைப் பதிவுகள் இல்லை. முதலில் ஒரு பிரச்சினையைப் பதிவு செய்யவும்."
        return "There are no registered problem reports in MySQL yet. Register a report to get a data-based summary."

    ranked, high_count = _priority_summary(problems)
    asks_to_connect = any(term in text for term in ("connect", "related", "link"))
    asks_road_and_water = any(term in text for term in ("road", "roads")) and "water" in text
    if asks_to_connect or asks_road_and_water:
        return _connectivity_answer(problems)

    if _is_tamil(text):
        top = ranked[:3]
        summary = (
            f"MySQL-ல் {len(problems)} பிரச்சினைப் பதிவுகள் உள்ளன. "
            f"அவற்றில் {high_count} உயர் முன்னுரிமை."
        )
        if top:
            items = " ".join(
                f"பதிவு எண் {item['id']}, {item['village']}, {item['priority']}."
                for item in top
            )
            return f"{summary} முன்னுரிமைப் பதிவுகள்: {items}"
        return summary

    if any(term in text for term in ("summar", "grievance", "complaint", "all issues", "overview")):
        categories = {}
        villages = set()
        for problem in problems:
            categories[problem["category"]] = categories.get(problem["category"], 0) + 1
            villages.add(problem["village"])
        category_summary = ", ".join(
            f"{category}: {count}"
            for category, count in sorted(categories.items(), key=lambda item: (-item[1], item[0]))
        )
        return (
            f"There are {len(problems)} registered reports across {len(villages)} villages; "
            f"{high_count} rank High. Reports by category: {category_summary}."
        )

    if any(term in text for term in ("priority", "urgent", "top", "high")):
        lines = [f"Top priority issues from {len(problems)} live MySQL reports:"]
        for problem in ranked[:5]:
            lines.append(
                f"- #{problem['id']} {problem['title']} — {problem['village']}, "
                f"{problem['category']}, {problem['priority']} ({problem['score']}/100). "
                f"{recommend_action(problem)}"
            )
        return "\n".join(lines)

    return (
        f"MySQL currently has {len(problems)} problem reports across "
        f"{len({problem['village'] for problem in problems})} villages, with "
        f"{high_count} ranked High. Ask for top priorities, a grievance summary, "
        "or possible road/water connections."
    )


def _llm_context(problems):
    ranked, _ = _priority_summary(problems)
    related = find_related_problems(problems)
    included = ranked[:MAX_CHAT_REPORTS]
    included_ids = {problem["id"] for problem in included}
    records = [
        {
            "report_id": problem["id"],
            "village": problem["village"],
            "category": problem["category"],
            "urgency": problem["urgency"],
            "public_impact": problem["public_impact"],
            "affected_residents": problem["affected_residents"],
            "priority": problem["priority"],
            "priority_score": problem["score"],
            "related_report_ids": [
                item["id"]
                for item in related[problem["id"]]
                if item["id"] in included_ids
            ],
            "suggested_action": recommend_action(problem),
        }
        for problem in included
    ]
    return {
        "total_report_count": len(problems),
        "included_report_count": len(records),
        "truncated": len(problems) > MAX_CHAT_REPORTS,
        "reports": records,
    }


def _configured_llm_answer(message, problems):
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None

    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    try:
        body = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Answer only from the supplied current village problem metadata. "
                        "Do not invent records, titles, resolution status, budgets, or facts. "
                        "Use report IDs when citing records. The supplied records omit free-text "
                        "titles and descriptions to protect reporter privacy. Say when the data "
                        "does not support an answer. The context includes a truncation flag; "
                        "do not claim a partial set is the complete report set. Keep the answer concise."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Village problem data (JSON): {json.dumps(_llm_context(problems), ensure_ascii=False)}\n\n"
                        f"Question: {message}"
                    ),
                },
            ],
            "temperature": 0.1,
        }
        request = Request(
            f"{base_url}/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=8) as response:
            result = json.loads(response.read(1_000_000).decode("utf-8"))
    except (HTTPException, OSError, UnicodeDecodeError, ValueError):
        logger.warning("Configured chat LLM unavailable; using local report-based answer.")
        return None

    if not isinstance(result, dict):
        logger.warning("Configured chat LLM returned an invalid response; using local answer.")
        return None
    choices = result.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        logger.warning("Configured chat LLM returned an invalid response; using local answer.")
        return None
    response_message = choices[0].get("message")
    answer = response_message.get("content") if isinstance(response_message, dict) else None
    if not isinstance(answer, str) or not answer.strip():
        logger.warning("Configured chat LLM returned no answer; using local answer.")
        return None
    return answer.strip()


def answer_village_question(message, problems):
    llm_answer = _configured_llm_answer(message, problems)
    if llm_answer:
        return {"answer": llm_answer, "mode": "llm"}
    return {"answer": local_chat_answer(message, problems), "mode": "local"}
