"""Thin LLM wrapper for AI-powered flashcards and quizzes.
Uses the Groq API (same approach as Cheeky-Shrimps-Encode-Hackathon).
"""

import os
import re
import random
import logging

from dotenv import load_dotenv

# Load .env relative to this file's location so CWD doesn't matter
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"), override=True)

log = logging.getLogger(__name__)

_API_KEY = os.getenv("GROQ_API_KEY", "")
_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
_STRONG_MODEL = os.getenv("GROQ_STRONG_MODEL", "llama-3.3-70b-versatile")


def _client():
    """Lazy-load the Groq client so import doesn't fail without the key."""
    from groq import Groq
    return Groq(api_key=_API_KEY)


def generate_text(prompt: str, strong: bool = False, max_tokens: int = 512) -> str:
    """Send a prompt to Groq and return the text response."""
    if not _API_KEY:
        return "__NO_KEY__"
    model = _STRONG_MODEL if strong else _MODEL
    try:
        completion = _client().chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
        )
        return completion.choices[0].message.content or ""
    except Exception as exc:
        log.error("Groq call failed: %s", exc)
        return f"__ERROR__: {exc}"


# ─── Prompt builders (ported from Cheeky-Shrimps) ────────────────────────────

def _flashcard_prompt(concept: str, context: str) -> str:
    return (
        f"Create 5 flashcards about '{concept}' in the context of '{context}'. "
        f"Reply with ONLY the flashcards in this exact format, nothing else:\n"
        f"Title1|Question1|Answer1||Title2|Question2|Answer2||Title3|Question3|Answer3||"
        f"Title4|Question4|Answer4||Title5|Question5|Answer5\n"
        f"Rules: use || between cards, use | between title/question/answer, "
        f"no labels like Q: or A:, no numbering, no extra text before or after."
    )


def _quiz_prompt(concept: str, context: str, cards: list[dict]) -> str:
    questions = "\n".join(
        [f"Q{i+1}: {c['q']} | ANSWER: {c['a']}" for i, c in enumerate(cards)]
    )
    return (
        f"For each question below about '{concept}' (in the context of '{context}'), "
        f"generate 3 wrong answer options that represent COMMON MISCONCEPTIONS or "
        f"conceptually adjacent but incorrect ideas — not obviously wrong answers.\n"
        f"Format EXACTLY as: Q1|wrong1|wrong2|wrong3||Q2|wrong1|wrong2|wrong3 etc. "
        f"Nothing else.\n{questions}"
    )


def _weakness_prompt(wrong_answers: list[dict]) -> str:
    lines = "\n".join(
        f"- Concept: {w['concept']} | Q: {w['question']} | Correct: {w['correct']} | Given: {w['chosen']}"
        for w in wrong_answers
    )
    return (
        f"A student got the following quiz questions wrong:\n\n{lines}\n\n"
        f"Based on these mistakes:\n"
        f"1. Identify the 1-2 core knowledge gaps.\n"
        f"2. Give a concise, targeted explanation (3-5 sentences) addressing those gaps.\n"
        f"3. Suggest 1-2 specific things they should review next.\n\n"
        f"Be direct and practical. No preamble."
    )


# ─── Parsers ──────────────────────────────────────────────────────────────────

_LABEL_RE = re.compile(r'^[QqAa]\d*[:\.\)]\s*', re.UNICODE)


def _clean(text: str) -> str:
    return _LABEL_RE.sub("", text.strip()).strip().rstrip(",")


def parse_flashcards(response: str) -> list[dict]:
    """Parse flashcard response into list of {title, q, a} dicts."""
    text = response.strip()
    raw_cards = [c.strip() for c in text.split("||") if c.strip()]

    if len(raw_cards) <= 1:
        raw_cards = [
            line.strip()
            for line in text.splitlines()
            if line.strip() and "|" in line
        ]

    cards = []
    for card in raw_cards:
        parts = [p.strip() for p in card.split("|")]
        parts = [p for p in parts if p]
        if len(parts) >= 3:
            cards.append({"title": _clean(parts[0]), "q": _clean(parts[1]), "a": _clean(parts[2])})
        elif len(parts) == 2:
            cards.append({"title": "", "q": _clean(parts[0]), "a": _clean(parts[1])})

    return cards


def parse_quiz_options(response: str, cards: list[dict]) -> list[dict]:
    """Merge LLM-generated wrong options with correct answers into quiz questions."""
    quiz = []
    for i, block in enumerate(response.strip().split("||")):
        parts = block.strip().split("|")
        if len(parts) >= 4 and i < len(cards):
            wrongs = [p.strip() for p in parts[1:4]]
            correct = cards[i]["a"]
            options = wrongs + [correct]
            random.shuffle(options)
            quiz.append({
                "q": cards[i]["q"],
                "options": options,
                "answer": correct,
            })
    return quiz


# ─── High-level helpers called from routes ───────────────────────────────────

def get_flashcards(concept: str, context: str = "machine learning") -> list[dict]:
    """Generate and return flashcards for a concept."""
    resp = generate_text(_flashcard_prompt(concept, context))
    if resp.startswith("__"):
        return []
    return parse_flashcards(resp)


def get_quiz(concept: str, context: str, cards: list[dict]) -> list[dict]:
    """Generate multiple-choice quiz questions from existing flashcards."""
    resp = generate_text(_quiz_prompt(concept, context, cards))
    if resp.startswith("__"):
        # Fallback: use flashcard a/q pairs without wrong options
        return [{"q": c["q"], "options": [c["a"]], "answer": c["a"]} for c in cards]
    return parse_quiz_options(resp, cards)


def get_weakness_report(wrong_answers: list[dict]) -> str:
    """Ask the LLM to diagnose gaps and suggest remediation."""
    if not wrong_answers:
        return "No mistakes recorded yet — keep quizzing!"
    resp = generate_text(_weakness_prompt(wrong_answers), strong=True, max_tokens=512)
    if resp.startswith("__"):
        return "Could not generate report — make sure GROQ_API_KEY is set."
    return resp
