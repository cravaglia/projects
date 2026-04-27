# NiCE Feedback Management Help Agent

A conversational help agent that answers product questions about **NiCE Feedback Management** using its official online help articles and setup guides.

## Features

- Answers questions based only on NiCE Feedback Management documentation
- Asks clarifying questions when a query is ambiguous
- Provides source links (official NiCE help URLs) with every answer
- Professional, expert tone — no filler commentary
- Falls back to a clear message when an answer cannot be found
- Multi-turn conversation memory within a session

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

4. **Start the server**

   ```bash
   python app.py
   ```

5. **Open the chat interface**

   Navigate to [http://localhost:5000](http://localhost:5000) in your browser.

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
├── app.py              # Flask server — chat API endpoint
├── system_prompt.py    # Agent persona, rules, and source knowledge base
├── requirements.txt    # Python dependencies
├── .env.example        # Environment variable template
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

## Customization

- **System prompt / sources**: Edit `system_prompt.py` to add topics, update URLs, or adjust agent behavior.
- **Model**: Change `OPENAI_MODEL` in `.env` to use a different OpenAI model.
- **History depth**: Adjust `MAX_HISTORY` in `app.py` to control how many conversation turns the agent retains.
