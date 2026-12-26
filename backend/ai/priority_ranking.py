import math


def rank_problems(problems):
    ranked = []
    for problem in problems:
        urgency = int(problem["urgency"])
        impact = int(problem["public_impact"])
        affected = max(0, int(problem["affected_residents"]))
        affected_score = min(math.log10(affected + 1) / 4, 1) * 100
        score = (urgency / 5 * 45) + (impact / 5 * 35) + (affected_score * 0.20)
        priority = "High" if score >= 70 else "Medium" if score >= 40 else "Low"
        ranked.append(
            {
                **problem,
                "score": round(score, 1),
                "priority": priority,
            }
        )
    return sorted(ranked, key=lambda problem: problem["score"], reverse=True)
