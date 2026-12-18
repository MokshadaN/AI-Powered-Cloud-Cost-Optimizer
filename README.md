# AI-Powered Cloud Cost Optimizer

A menu-driven Python CLI that accepts a plain-English project description, extracts a structured project profile with an LLM, generates synthetic cloud billing records, analyses costs against a monthly INR budget, and produces actionable multi-cloud optimization recommendations.

## Project status

Phase 0: project scaffold and data contracts. Implementation phases will fill in the services and CLI.

## Requirements

- Python 3.10+
- An API token for Hugging Face Inference Providers or another OpenAI-compatible chat-completions provider

## Setup (Windows PowerShell)

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and provide your LLM API token. Never commit `.env` or share the token.

## Run

The CLI entry point will be added in a later phase. For now, validate the project scaffold with:

```powershell
python -m pytest
```

## Architecture

- `app/llm`: provider configuration and LLM client
- `app/services`: profile extraction, billing generation, cost analysis and recommendations
- `app/validators`: Pydantic data contracts
- `app/utils`: shared file operations
- `data`: project description, profile and billing artifacts
- `reports`: generated optimization reports
- `tests`: automated tests

## Tools Used

- Python, Pydantic, pytest and the OpenAI-compatible chat completions client.
- AI assistance: ChatGPT (planning, implementation support and review). The submitted code should be reviewed and understood by the author.
