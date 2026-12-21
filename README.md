# AI-Powered Cloud Cost Optimizer

A menu-driven Python CLI that accepts a plain-English project description, extracts a structured project profile with an LLM, generates budget-aware synthetic cloud billing records, performs deterministic cost analysis in Python, and produces actionable multi-cloud optimization recommendations.

## Workflow

1. **Project Description** (`data/project_description.txt`) — Plain-English requirements entered via the CLI.
2. **Profile Extraction** (`data/project_profile.json`) — LLM-extracted project name, monthly INR budget, tech stack, and non-functional requirements validated with Pydantic.
3. **Synthetic Billing Generation** (`data/mock_billing.json`) — 12–20 LLM-generated billing records distributed across Compute, Database, Storage, Networking, and Monitoring.
4. **Cost Analysis & Recommendations** (`reports/cost_optimization_report.json`) — Deterministic Python cost aggregation and budget variance paired with 6–10 multi-cloud, free-tier, and open-source optimization recommendations.
5. **Export** — Export reports as `.json`, `.txt`, or `.html`.

## Tech Stack

- **Language:** Python 3.10+ (tested on Python 3.13)
- **HTTP / LLM Client:** `httpx` calling OpenAI-compatible `/chat/completions` endpoints
- **LLM Providers:** Google Gemini (`gemini-2.5-flash` via Google AI Studio OpenAI-compatible endpoint) with automatic fallback to Groq (`openai/gpt-oss-120b`), or any OpenAI-compatible provider
- **Validation & Configuration:** `pydantic`, `pydantic-settings`, `python-dotenv`
- **Testing:** `pytest`

## Setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

> Note: Invoking `python -m pip` and `python -m pytest` avoids Windows Application Control policies that can block generated `.exe` wrappers inside `.venv\Scripts\`.

## API Configuration

Edit `.env` and set your credentials (never commit `.env`):

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
GEMINI_MODEL=gemini-2.5-flash

GROQ_API_KEY=your_groq_api_key_here
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_MODEL=openai/gpt-oss-120b
```

If `GEMINI_API_KEY` and `GROQ_API_KEY` are both omitted, the client falls back to `LLM_API_KEY`, `LLM_BASE_URL`, and `LLM_MODEL`.

## Running the Application

Start the interactive CLI:

```powershell
python -m app.main
```

Optional provider-specific synthetic billing mode (`cloud-agnostic`, `aws`, `azure`, or `gcp`):

```powershell
python -m app.main --provider azure
python -m app.main --provider gcp
```

### CLI Menu

```text
========================================
       AI CLOUD COST OPTIMIZER
========================================

1. Enter a new project description
2. Run Complete Cost Analysis
3. View Recommendations
4. Export Report
5. Exit
```

- **Option 1:** Enter a multi-line project description (press Enter on a blank line to finish) and save to `data/project_description.txt`.
- **Option 2:** Run profile extraction, synthetic billing generation, and cost analysis/recommendations end-to-end.
- **Option 3:** Display the formatted budget summary, service cost breakdown, and recommendations.
- **Option 4:** Export the report to `.json`, `.txt`, or `.html` (by file path or typing `json`, `txt`, or `html`).
- **Option 5:** Exit the application.

## Running Tests

```powershell
python -m pytest -v
```

Feature test inputs and expected outputs are organized under `tests/test1_profile_extraction_1/` through `tests/test8_error_handling_1/`, executed by `tests/test_feature_cases.py` alongside unit and CLI tests (54 tests total).

## Sample Input & Output

- **Input:** `data/project_description.txt`

```text
Hi, I want to build a market analysis tool for e-commerce.The tool should track the highest-selling products each month.For the front end, I am using React, for the backend Node.js, and MongoDB for storing the data.I will use Nginx as a proxy server and AWS for hosting.My monthly budget is 3000 INR.
```

- **Generated Profile:** `data/project_profile.json` (`E-commerce Market Analysis Tool`, `budget_inr_per_month: 3000`)
- **Generated Billing:** `data/mock_billing.json` (12 records across Compute, Database, Monitoring, Networking, and Storage totaling `INR 2,500.00`)
- **Generated Report:** `reports/cost_optimization_report.json` (`budget_variance: -500.0`, `is_over_budget: false`, 7 recommendations with estimated potential savings of `INR 1,380.00` / `55.2%` — treated strictly as estimates, not guaranteed reductions)

### Complete Example Runs (`runs/`)

Each folder under `runs/` contains the full end-to-end pipeline artifacts (`project_description.txt`, `project_profile.json`, `mock_billing.json`, `cost_optimization_report.json`, and `cost_optimization_report.html`):

| Folder | Project | Mode | Cost vs Budget (INR) | Variance | Recommendations | Est. Potential Savings |
| --- | --- | --- | --- | --- | --- | --- |
| `runs/run1_food_delivery/` | Food Delivery App | cloud-agnostic | 21,615 / 25,000 | -3,385 (within) | 8 | INR 7,370 (34.10%) |
| `runs/run2_saas_analytics_azure/` | SaaS Analytics Dashboard | azure | 34,000 / 35,000 | -1,000 (within) | 9 | INR 10,550 (31.03%) |
| `runs/run3_ecommerce_within_budget/` | E-commerce Market Analysis Tool | cloud-agnostic | 2,500 / 3,000 | -500 (within) | 7 | INR 1,380 (55.20%) |
| `runs/run4_video_portal_over_budget/` | 4K Video Transcoding and AI Captioning Platform | cloud-agnostic | 12,068 / 12,000 | +68 (over budget) | 6 | INR 2,598 (21.53%) |

## Architecture

- `app/main.py` — CLI entry point and `--provider` argument parsing
- `app/cli.py` — Menu loop, report formatting, and `.json`/`.txt`/`.html` export
- `app/config.py` — `.env` settings and provider fallback chain (`Settings`)
- `app/llm/client.py` — `httpx`-based chat completions client with retry and provider fallback
- `app/llm/prompts.py` — Prompt builders for profile extraction, synthetic billing, and recommendations
- `app/services/profile_extractor.py` — Saves project description and extracts validated `ProjectProfile`
- `app/services/billing_generator.py` — Generates and validates 12–20 `BillingRecord` items across all 5 categories
- `app/services/cost_analyzer.py` — Deterministic Python spend aggregation, high-cost flagging, and budget variance
- `app/services/recommendation_engine.py` — Generates 6–10 recommendations and deterministic report summary
- `app/validators/schemas.py` — Strict Pydantic schemas and arithmetic invariants
- `app/utils/file_handler.py` — UTF-8 text and JSON file helpers
- `app/utils/html_report.py` — HTML report renderer
- `data/` — Sample project description, profile, and mock billing JSON
- `reports/` — Sample cost optimization report JSON
- `runs/` — Four complete end-to-end workflow runs (including Azure and over-budget examples with HTML reports)
- `tests/` — Unit, CLI, bonus-feature, and feature-folder (`input.txt` / `expected_output.txt`) tests

## Tools Used

- Python, `httpx`, Pydantic, `pydantic-settings`, `python-dotenv`, and `pytest`.
- Google Gemini and Groq APIs for LLM inference.
- AI assistance (Antigravity / Gemini) was used during implementation, test organization, and code review; all modules and tests were reviewed and verified by the author.
