# NiCE Feedback Management Help Agent

A conversational help agent that answers product questions about **NiCE Feedback Management** using its official online help articles and setup guides.

## Features

- Answers questions based only on NiCE Feedback Management documentation
- Asks clarifying questions when a query is ambiguous
- Provides source links (official NiCE help URLs) with every answer
- Professional, expert tone — no filler commentary
- Falls back to a clear message when an answer cannot be found
- Multi-turn conversation memory within a session
- **RAG-style grounding**: crawls the live help site and injects relevant article content per query for accurate, up-to-date answers

## Requirements

- Python 3.10+
- An [OpenAI API key](https://platform.openai.com/api-keys) (GPT-4o recommended)

## Setup

1. **Clone / navigate to this directory**

   ```bash
   cd nice-feedback-agent
   ```

2. **Create a virtual environment and install dependencies**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Configure environment variables**

   ```bash
   cp .env.example .env
   ```

   Edit `.env` and set your values:

   | Variable | Description |
   |---|---|
   | `OPENAI_API_KEY` | Your OpenAI API key |
   | `OPENAI_MODEL` | Model name (default: `gpt-4o`) |
   | `FLASK_SECRET_KEY` | Random secret for Flask sessions |
   | `FLASK_DEBUG` | Set `true` for development hot-reload |
   | `PORT` | Server port (default: `5000`) |

4. **Build the knowledge base** (recommended — see [Crawling the knowledgebase](#crawling-the-knowledgebase))

   ```bash
   python crawl.py
   ```

5. **Start the server**

   ```bash
   python app.py
   ```

6. **Open the chat interface**

   Navigate to [http://localhost:5000](http://localhost:5000) in your browser.

## Crawling the knowledgebase

The crawler starts at the NiCE Feedback Management overview page and follows all
links up to **two levels deep**, staying strictly within the `/content/feedback/`
path so that articles about other NICE products are never collected.

```bash
# Default: starts from the Feedback Management overview page
python crawl.py

# Custom options
python crawl.py --start-url https://help.nice-incontact.com/content/feedback/feedbackmanagement.htm
python crawl.py --output /path/to/knowledge_base.json
python crawl.py --delay 1.0   # polite delay between requests (seconds)
```

The crawler writes `knowledge_base.json` in the project directory. This file is
listed in `.gitignore` because it is a generated artifact — re-run the crawler
any time the help site is updated.

Once `knowledge_base.json` exists, the agent automatically loads it on startup.
For each user query, the top-4 most relevant articles are retrieved by keyword
scoring and injected into the model context as grounding material. The agent's
answers are therefore based on the **actual text** of the help articles, not just
the model's training data.

### Why depth-2 only?

The starting page links to all top-level section pages (depth 1). Those section
pages link to every individual article in that section (depth 2). Going deeper
would follow links within articles to other sections — and potentially to
non-Feedback-Management content — so depth 2 captures the complete Feedback
Management article set without over-crawling.

## Usage

Type any NiCE Feedback Management question in the chat box and press **Enter** (or click the send button). Use **Shift + Enter** for multi-line input.

### Example questions

- "How do I create a post-call IVR survey?"
- "What question types are available in the Survey Designer?"
- "How can I set up an alert for detractor responses?"
- "What reports are available for NPS tracking?"
- "How do I integrate Feedback Management with NICE CXone?"

## Architecture

```
nice-feedback-agent/
├── app.py              # Flask server — chat API endpoint with RAG injection
├── crawl.py            # Knowledgebase crawler (depth-2, /content/feedback/ only)
├── retriever.py        # Keyword-based article retriever and context formatter
├── system_prompt.py    # Agent persona, rules, and fallback source list
├── requirements.txt    # Python dependencies
├── .env.example        # Environment variable template
├── tests.py            # Unit tests for all modules
└── static/
    ├── index.html      # Chat UI
    ├── style.css       # Styles
    └── script.js       # Client-side chat logic
```

### Chat API

`POST /chat`

**Request body**

```json
{
  "message": "How do I create a survey?",
  "history": [
    { "role": "user", "content": "..." },
    { "role": "assistant", "content": "..." }
  ]
}
```

**Response**

```json
{
  "reply": "To create a survey in NiCE Feedback Management, navigate to…\n\nSources:\n- https://help.nice-incontact.com/content/feedback/surveys/surveydesigner.htm"
}
```

### How RAG injection works

```
User query
    │
    ▼
retriever.find_relevant_articles(query, top_n=4)
    │  keyword-scores each article in knowledge_base.json
    │  title matches count 3×; stop-words ignored
    ▼
Top-N articles → retriever.format_context_block(articles)
    │
    ▼
Messages to OpenAI:
  [system: base prompt + rules]
  [system: relevant article content]   ← only present when KB is loaded
  [... conversation history ...]
  [user: question]
```

## Customization

- **Crawler scope**: Change `CONTENT_PATH_PREFIX` in `crawl.py` if the URL structure changes.
- **System prompt / sources**: Edit `system_prompt.py` to adjust agent rules or the fallback URL list.
- **Model**: Change `OPENAI_MODEL` in `.env` to use a different OpenAI model.
- **History depth**: Adjust `MAX_HISTORY` in `app.py` to control how many conversation turns the agent retains.
- **Retrieval width**: Adjust `top_n` in the `find_relevant_articles` call in `app.py`.
