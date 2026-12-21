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

### Additional: Web Frontend (Optional)

In addition to the CLI, you can run a lightweight browser UI powered by Python's built-in HTTP server (no extra packages required):

```powershell
python -m app.web
```

Then open http://127.0.0.1:8000 in your browser (or specify `--host` and `--port`, e.g. `python -m app.web --port 8080`). From the UI you can enter a project description, pick a billing mode (`cloud-agnostic`, `aws`, `azure`, `gcp`), run the full pipeline, inspect service cost bars, recommendations, and billing records, and download `.json`, `.txt`, or `.html` reports.

## Running Tests

```powershell
python -m pytest -v
```

Feature test inputs and expected outputs are organized under `tests/test1_profile_extraction_1/` through `tests/test8_error_handling_1/`, executed by `tests/test_feature_cases.py` alongside unit, CLI, and web tests (57 tests total).

## Sample Input & Output

- **Input:** `data/project_description.txt`

```text
Hi, I want to build a market analysis tool for e-commerce.The tool should track the highest-selling products each month.For the front end, I am using React, for the backend Node.js, and MongoDB for storing the data.I will use Nginx as a proxy server and AWS for hosting.My monthly budget is 3000 INR.
```

- **Generated Profile (`data/project_profile.json`):**

```json
{
  "name": "E-commerce Market Analysis Tool",
  "budget_inr_per_month": 3000,
  "description": "A market analysis tool for e-commerce that tracks the highest-selling products each month.",
  "tech_stack": {
    "frontend": "React",
    "backend": "Node.js",
    "database": "MongoDB",
    "proxy_server": "Nginx",
    "hosting": "AWS"
  },
  "non_functional_requirements": []
}
```

- **Generated Billing (`data/mock_billing.json` — 2 of 12 records across Compute, Database, Monitoring, Networking, and Storage totaling `INR 2,500.00`):**

```json
[
  {
    "month": "2025-01",
    "service": "Compute",
    "resource_id": "i-08a7b6c5d4e3f2a1b",
    "region": "ap-south-1",
    "usage_type": "on-demand",
    "usage_quantity": 744.0,
    "unit": "hours",
    "cost_inr": 450.0,
    "desc": "Node.js backend API server instance"
  },
  {
    "month": "2025-01",
    "service": "Database",
    "resource_id": "mongo-prod-cluster-01",
    "region": "ap-south-1",
    "usage_type": "managed-db",
    "usage_quantity": 744.0,
    "unit": "hours",
    "cost_inr": 600.0,
    "desc": "Primary MongoDB cluster for product sales catalog"
  }
]
```

- **Generated Report (`reports/cost_optimization_report.json` — showing `analysis`, 1 of 7 recommendations, and `summary`):**

```json
{
  "project_name": "E-commerce Market Analysis Tool",
  "analysis": {
    "total_monthly_cost": 2500.0,
    "budget": 3000.0,
    "budget_variance": -500.0,
    "service_costs": {
      "Compute": 1070.0,
      "Database": 700.0,
      "Networking": 400.0,
      "Storage": 165.0,
      "Monitoring": 165.0
    },
    "high_cost_services": {
      "Compute": 1070.0,
      "Database": 700.0
    },
    "is_over_budget": false
  },
  "recommendations": [
    {
      "title": "Consolidate and right-size on-demand EC2 instances",
      "service": "Compute",
      "current_cost": 1070.0,
      "potential_savings": 300.0,
      "recommendation_type": "right_sizing",
      "description": "Combine the three always-on EC2 instances into a single t3.medium, move the worker node to a spot instance, and decommission the idle staging server to reduce on-demand charges.",
      "implementation_effort": "medium",
      "risk_level": "medium",
      "steps": [
        "Analyze CPU/memory utilization of the three instances over the past month.",
        "Select an appropriate t3.medium size that covers peak load.",
        "Create an AMI from the existing backend instance and launch the new consolidated instance.",
        "Configure the worker node as a spot instance with fallback to on-demand.",
        "Terminate the original three instances and the staging server."
      ],
      "cloud_providers": [
        "AWS"
      ]
    }
  ],
  "summary": {
    "total_potential_savings": 1380.0,
    "savings_percentage": 55.2,
    "recommendations_count": 7,
    "high_impact_recommendations": 2,
    "savings_disclaimer": "Potential savings are estimates, not guaranteed reductions."
  }
}
```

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
- `app/web.py` — Lightweight HTTP server and `/api/state`, `/api/analyze`, `/api/export` endpoints
- `app/web_ui.html` — Single-page browser frontend for running analyses and viewing/exporting reports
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
