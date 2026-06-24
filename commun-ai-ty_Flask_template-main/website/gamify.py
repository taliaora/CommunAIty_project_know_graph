"""Gamification blueprint — flashcards and quizzes for the knowledge graph.

Routes
------
GET  /gamify                     → hub page (choose a concept)
GET  /gamify/flashcards/<concept> → flashcard flip view
GET  /gamify/quiz/<concept>       → start a multiple-choice quiz
POST /gamify/quiz/<concept>       → submit answers, return results + weakness report
GET  /gamify/api/flashcards/<concept> → JSON: generate + return flashcards
"""

from flask import Blueprint, render_template, request, jsonify, session
from .llm import get_flashcards, get_quiz, get_weakness_report

gamify_bp = Blueprint("gamify", __name__)

# ─── All ML concepts from ml_journey.html ────────────────────────────────────

ML_CONCEPTS = {
    "supervised": {
        "title": "Supervised learning",
        "plain": "Teaching a computer to predict an answer by showing it many labelled examples.",
        "category": "goal",
    },
    "data": {
        "title": "Data",
        "plain": "All the examples we learn from — each with features (inputs) and a target (correct answer).",
        "category": "data",
    },
    "learner": {
        "title": "Learner",
        "plain": "The algorithm that searches through possible models and picks the best-fitting one.",
        "category": "learning",
    },
    "model": {
        "title": "Model",
        "plain": "The rule that maps features to a prediction — a function: features in, guess out.",
        "category": "model",
    },
    "features": {
        "title": "Features",
        "plain": "The input measurements that describe each example, written x.",
        "category": "data",
    },
    "target": {
        "title": "Target",
        "plain": "The correct answer for each example that we are trying to predict, written y.",
        "category": "data",
    },
    "loss": {
        "title": "Loss function",
        "plain": "A score for how wrong one single prediction is — bigger loss means bigger mistake.",
        "category": "learning",
    },
    "parameters": {
        "title": "Parameters",
        "plain": "The adjustable numbers (knobs) inside a model, written θ.",
        "category": "model",
    },
    "task": {
        "title": "Task",
        "plain": "Whether we want a number (regression) or a category (classification) as the answer.",
        "category": "task",
    },
    "risk": {
        "title": "Empirical risk",
        "plain": "The total mistake of a model over the whole dataset — the sum of all individual losses.",
        "category": "learning",
    },
    "hypothesis": {
        "title": "Hypothesis space",
        "plain": "The family of model shapes the learner is allowed to choose from.",
        "category": "model",
    },
    "erm": {
        "title": "Empirical risk minimization",
        "plain": "The actual learning step: adjust parameters until the total mistake is as small as possible.",
        "category": "learning",
    },
}

CONTEXT = "supervised machine learning"


# ─── API ──────────────────────────────────────────────────────────────────────

@gamify_bp.route("/api/flashcards/<concept_id>")
def api_flashcards(concept_id: str):
    """Return generated flashcards as JSON (called via fetch from the browser)."""
    concept = ML_CONCEPTS.get(concept_id)
    if not concept:
        return jsonify({"error": "Unknown concept"}), 404
    cards = get_flashcards(concept["title"], CONTEXT)
    return jsonify({"concept": concept["title"], "cards": cards})


# ─── Hub ─────────────────────────────────────────────────────────────────────

@gamify_bp.route("/gamify")
def hub():
    return render_template("gamify_hub.html", concepts=ML_CONCEPTS)


# ─── Flashcards ──────────────────────────────────────────────────────────────

@gamify_bp.route("/gamify/flashcards/<concept_id>")
def flashcards(concept_id: str):
    concept = ML_CONCEPTS.get(concept_id)
    if not concept:
        return "Concept not found", 404
    cards = get_flashcards(concept["title"], CONTEXT)
    return render_template(
        "flashcards.html",
        concept_id=concept_id,
        concept=concept,
        cards=cards,
        concepts=ML_CONCEPTS,
    )


# ─── Quiz ────────────────────────────────────────────────────────────────────

@gamify_bp.route("/gamify/quiz/<concept_id>", methods=["GET"])
def quiz_start(concept_id: str):
    concept = ML_CONCEPTS.get(concept_id)
    if not concept:
        return "Concept not found", 404
    # Generate flashcards first, then build quiz from them
    cards = get_flashcards(concept["title"], CONTEXT)
    quiz = get_quiz(concept["title"], CONTEXT, cards) if cards else []
    # Store in session for answer checking
    session[f"quiz_{concept_id}"] = quiz
    return render_template(
        "quiz.html",
        concept_id=concept_id,
        concept=concept,
        quiz=quiz,
        concepts=ML_CONCEPTS,
    )


@gamify_bp.route("/gamify/quiz/<concept_id>", methods=["POST"])
def quiz_submit(concept_id: str):
    concept = ML_CONCEPTS.get(concept_id)
    if not concept:
        return "Concept not found", 404

    quiz = session.get(f"quiz_{concept_id}", [])
    answers = request.get_json() or {}

    results = []
    wrong_answers = []
    score = 0

    for i, q in enumerate(quiz):
        chosen = answers.get(str(i), "")
        correct = q["answer"]
        was_correct = chosen.strip() == correct.strip()
        if was_correct:
            score += 1
        else:
            wrong_answers.append({
                "concept": concept["title"],
                "question": q["q"],
                "correct": correct,
                "chosen": chosen,
            })
        results.append({
            "q": q["q"],
            "chosen": chosen,
            "answer": correct,
            "correct": was_correct,
            "options": q["options"],
        })

    # Persist wrong answers in session for weakness report
    existing = session.get("wrong_answers", [])
    session["wrong_answers"] = existing + wrong_answers

    weakness = ""
    if wrong_answers:
        weakness = get_weakness_report(wrong_answers)

    return jsonify({
        "score": score,
        "total": len(quiz),
        "results": results,
        "weakness": weakness,
    })


@gamify_bp.route("/gamify/weakness-report")
def weakness_report():
    """Full weakness report across all quizzes taken this session."""
    wrong = session.get("wrong_answers", [])
    report = get_weakness_report(wrong) if wrong else "No mistakes recorded yet — keep quizzing!"
    return render_template(
        "weakness_report.html",
        report=report,
        wrong_count=len(wrong),
        concepts=ML_CONCEPTS,
    )
