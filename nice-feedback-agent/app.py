"""
NiCE Feedback Management Help Agent — Flask backend.
"""

import os
import json
from flask import Flask, request, jsonify, send_from_directory
from openai import OpenAI
from dotenv import load_dotenv

from system_prompt import SYSTEM_PROMPT
from retriever import find_relevant_articles, format_context_block

load_dotenv()

app = Flask(__name__, static_folder="static", static_url_path="")
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-in-production")

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")

_openai_client = None


def get_client() -> OpenAI:
    """Return a shared OpenAI client, initialised on first use."""
    global _openai_client  # pylint: disable=global-statement
    if _openai_client is None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. "
                "Copy .env.example to .env and add your OpenAI API key."
            )
        _openai_client = OpenAI(api_key=api_key)
    return _openai_client

MAX_HISTORY = 20  # maximum number of user+assistant turns to keep in context


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/chat", methods=["POST"])
def chat():
    """
    Expects JSON body:
        {
            "message": "<user message>",
            "history": [{"role": "user"|"assistant", "content": "..."}]  // optional
        }
    Returns JSON:
        {
            "reply": "<assistant reply>"
        }
    """
    data = request.get_json(force=True, silent=True)
    if not data or not isinstance(data.get("message"), str) or not data["message"].strip():
        return jsonify({"error": "A non-empty 'message' field is required."}), 400

    user_message = data["message"].strip()
    history = data.get("history", [])

    # Validate and sanitize history
    if not isinstance(history, list):
        history = []
    sanitized_history = [
        {"role": turn["role"], "content": turn["content"]}
        for turn in history
        if isinstance(turn, dict)
        and turn.get("role") in ("user", "assistant")
        and isinstance(turn.get("content"), str)
    ]

    # Trim to MAX_HISTORY most recent turns
    sanitized_history = sanitized_history[-(MAX_HISTORY * 2):]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Inject relevant help-article content when the knowledge base is available
    context_block = format_context_block(find_relevant_articles(user_message))
    if context_block:
        messages.append({"role": "system", "content": context_block})

    messages += sanitized_history + [{"role": "user", "content": user_message}]

    try:
        response = get_client().chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=0.1,  # low temperature for consistent, factual responses
            max_tokens=1024,
        )
        reply = response.choices[0].message.content.strip()
    except Exception as exc:  # pylint: disable=broad-except
        app.logger.error("OpenAI API error: %s", exc)
        return jsonify({"error": "The agent encountered an error. Please try again."}), 502

    return jsonify({"reply": reply})


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
