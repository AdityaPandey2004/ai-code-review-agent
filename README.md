# AI Code Review Agent

An AI-powered GitHub Pull Request Code Review Agent built with Python, FastAPI, Google Gemini, and the GitHub App API.

The agent automatically reviews Python code changes in GitHub pull requests and publishes actionable inline review comments directly on GitHub.

## Features

- **Automated PR reviews:** Triggers reviews when a pull request is opened, reopened, or updated.
- **AI-powered analysis:** Uses Google Gemini to identify potential bugs, vulnerabilities, performance issues, and maintainability problems.
- **Changed-function scoping:** Preserves signatures and docstrings of unrelated top-level functions while omitting their bodies, with full-file fallbacks for class methods and module-level changes.
- **Structured review output:** Validates AI-generated findings using Pydantic models and enforces a minimum confidence threshold of `0.80`.
- **Diff-aware reviews:** Extracts changed lines, pins file fetches to a single PR head SHA, and filters findings to relevant changes.
- **Inline GitHub comments:** Publishes actionable feedback directly on pull requests.
- **GitHub App authentication:** Uses GitHub App JWTs and cached installation access tokens.
- **Webhook security:** Verifies incoming webhook requests using HMAC SHA-256 signatures and a repository allowlist.
- **Persistent event tracking:** Uses SQLite in WAL mode to track webhook deliveries and `(repository, pr_number, head_sha)` review state.
- **Duplicate protection and recovery:** Prevents repeated reviews of completed or in-flight events, skips superseded commits, and recovers interrupted processing records.
- **Automated testing:** Includes a pytest suite covering core application logic with mocked external APIs.

## Architecture

```text
GitHub Pull Request
        |
        v
GitHub App Webhook
        |
        v
Smee.io (Development Forwarding)
        |
        v
FastAPI Webhook Endpoint
        |
        v
Signature Verification
        |
        v
SQLite Event Tracking
        |
        v
Review Pipeline
        |
        +----------------------+
        |                      |
        v                      v
GitHub PR Data       Changed Line Extraction
        |                      |
        +----------+-----------+
                   |
                   v
           Gemini AI Reviewer
                   |
                   v
          Pydantic Validation
                   |
                   v
          Review Finding Filter
                   |
                   v
         GitHub Review Publisher
                   |
                   v
       Inline Comments on GitHub PR
```

## Tech Stack

| Technology | Purpose |
|---|---|
| Python | Core application |
| FastAPI | Webhook server |
| Google Gemini API | AI-powered code analysis |
| GitHub App API | Authentication and PR integration |
| SQLite | Persistent webhook state |
| Pydantic | Structured data validation |
| HTTPX | HTTP requests |
| PyJWT | GitHub App JWT authentication |
| Tree-sitter | Code parsing |
| Smee.io | Local webhook forwarding |
| pytest | Automated testing |
| pytest-cov | Test coverage |

## Project Structure

```text
ai-code-review-agent/
├── app/
│   ├── core/
│   │   └── github_auth.py
│   ├── schemas/
│   │   ├── pull_request.py
│   │   └── review.py
│   ├── services/
│   │   ├── ai_reviewer.py
│   │   ├── code_parser.py
│   │   ├── diff_parser.py
│   │   ├── github_pr.py
│   │   ├── review_pipeline.py
│   │   └── review_publisher.py
│   ├── main.py
│   ├── sample_average.py
│   └── webhook.py
├── tests/
│   ├── manual/
│   │   ├── benchmark/
│   │   │   ├── cases.py
│   │   │   └── run_benchmark.py
│   │   └── [manual integration scripts]
│   ├── test_ai_reviewer.py
│   ├── test_code_parser.py
│   ├── test_diff_parser.py
│   ├── test_github_auth.py
│   ├── test_github_pr.py
│   ├── test_review_pipeline.py
│   ├── test_review_publisher.py
│   ├── test_review_schema.py
│   ├── test_webhook.py
│   ├── test_webhook_database.py
│   └── test_webhook_processing.py
├── .gitignore
├── README.md
├── pytest.ini
├── requirements.txt
└── requirements-dev.txt
```

The `.env` file, GitHub private key, virtual environment, and SQLite runtime database are local files and must not be committed to GitHub.

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/AdityaPandey2004/ai-code-review-agent.git
cd ai-code-review-agent
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

For application use:

```bash
python -m pip install -r requirements.txt
```

For development and testing:

```bash
python -m pip install -r requirements-dev.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
GITHUB_APP_ID=your_github_app_id
GITHUB_PRIVATE_KEY_PATH=secrets/your-private-key.pem
GITHUB_ACCOUNT=your_github_username
GITHUB_REPOSITORY=your_github_username/your_repository_name

GITHUB_WEBHOOK_SECRET=your_webhook_secret

GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.1-flash-lite
```

Replace the placeholder values with your own credentials.

### 5. Configure the GitHub App

Create a GitHub App and configure:

- Generate and download its private key.
- Configure the webhook URL using your Smee.io channel.
- Set a webhook secret.
- Subscribe to the `Pull request` event.
- Grant the required repository permissions:
  - Pull requests: Read and write
  - Contents: Read
  - Metadata: Read

Install the GitHub App on the repository you want to review.

Place the downloaded private key inside the `secrets/` directory and ensure its path matches `GITHUB_PRIVATE_KEY_PATH`.

### 6. Configure Smee.io

Create a webhook channel at [Smee.io](https://smee.io/).

Use its generated URL as the webhook URL in your GitHub App settings.

Start forwarding webhook events to the local FastAPI server:

```bash
npx smee-client --url YOUR_SMEE_URL --path /webhook --port 8000
```

### 7. Start the application

In another terminal, activate the virtual environment and start the FastAPI server:

```bash
uvicorn app.webhook:app --host 0.0.0.0 --port 8000
```

The application is now ready to receive GitHub webhook events.

## How It Works

1. A developer opens, reopens, or updates a pull request.
2. GitHub sends a webhook event to the configured endpoint.
3. FastAPI verifies the webhook signature.
4. SQLite checks whether the delivery or `(repository, pr_number, head_sha)` commit has already been processed.
5. The review pipeline fetches the PR head SHA, retrieves changed files, and fetches file contents at that exact SHA.
6. `build_review_source()` scopes unrelated top-level function bodies while preserving signatures and docstrings, then prepares line-numbered Python code for Gemini.
7. AI-generated findings are validated using Pydantic and filtered to confidence `>= 0.80` and changed lines.
8. The review publisher submits inline comments to GitHub.
9. SQLite records the review status to prevent duplicate processing.

## Running Tests

The automated pytest suite covers schemas, code parsing, diff analysis, GitHub integration, AI review logic, review publishing, and webhook processing.

Run all automated tests:

```bash
python -m pytest -v
```

Run tests with coverage:

```bash
python -m pytest --cov=app --cov-report=term-missing
```

Run a specific test module:

```bash
python -m pytest tests/test_ai_reviewer.py -v
```

The automated tests mock external Gemini and GitHub API calls, allowing core application logic to be tested without making real API requests.

Manual integration scripts are available under `tests/manual/`. These may require valid GitHub and Gemini credentials.

The manual benchmark evaluates 24 synthetic cases (12 buggy and 12 clean) against live Gemini calls and reports precision, recall, F1 score, and API error counts separately from the automated test suite.

## Current Testing Status

- **Automated tests:** 123 passing
- **Overall application code coverage:** 91%
- **Review schema coverage:** 100%
- **Review publisher coverage:** 100%
- **GitHub PR service coverage:** 99%
- **GitHub authentication coverage:** 93%
- **AI reviewer coverage:** 92%
- **Webhook coverage:** 92%

Coverage figures are based on the current automated test suite and may change as the codebase evolves.

## Current Limitations

- The implementation currently focuses on Python code reviews.
- Smee.io is used for local webhook forwarding during development.
- SQLite provides persistent state for a single local application instance, not distributed multi-instance workers.
- Stale processing recovery runs on server startup and on redelivery after the configured stale timeout; there is no independent background job scheduler.
- If a PR fails mid-way on one file due to a transient Gemini or GitHub error, the pipeline fails the PR review rather than publishing partial results.
- The synthetic benchmark helps detect regressions but does not guarantee production-grade bug detection across arbitrary repositories.
- The application has not yet been hardened for multi-tenant cloud deployment.

## Future Improvements

- Support for additional programming languages.
- Improved review prioritization and confidence scoring.
- Background job queue and more robust retry mechanisms.
- Cloud deployment.
- Review analytics and reporting dashboard.

## Author

**Aditya Pandey**

GitHub: [AdityaPandey2004](https://github.com/AdityaPandey2004)