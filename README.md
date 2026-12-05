# AI Code Review Agent

An AI-powered GitHub Pull Request Code Review Agent built with Python, FastAPI, Google Gemini, and the GitHub App API.

The agent automatically reviews Python code changes in GitHub pull requests and publishes actionable inline review comments directly on GitHub.

## Features

- **Automated PR reviews:** Triggers reviews when a pull request is opened, reopened, or updated.
- **AI-powered analysis:** Uses Google Gemini to identify potential bugs, vulnerabilities, and code quality issues.
- **Structured review output:** Validates AI-generated findings using Pydantic models.
- **Diff-aware reviews:** Extracts changed lines and filters findings to relevant changes.
- **Inline GitHub comments:** Publishes actionable feedback directly on pull requests.
- **GitHub App authentication:** Uses GitHub App authentication and installation access tokens.
- **Webhook security:** Verifies incoming webhook requests using HMAC SHA-256 signatures.
- **Persistent event tracking:** Uses SQLite to track webhook deliveries and reviewed commits.
- **Duplicate protection:** Prevents repeated reviews of completed or currently processing events.
- **Retry handling:** Allows failed reviews and stale processing records to be reclaimed.
- **Automated testing:** Includes a pytest suite covering core application functionality.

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
│
├── app/
│   ├── core/
│   │   └── github_auth.py
│   │
│   ├── schemas/
│   │   ├── pull_request.py
│   │   └── review.py
│   │
│   ├── services/
│   │   ├── ai_reviewer.py
│   │   ├── code_parser.py
│   │   ├── diff_parser.py
│   │   ├── github_pr.py
│   │   ├── review_pipeline.py
│   │   └── review_publisher.py
│   │
│   ├── main.py
│   ├── sample_average.py
│   └── webhook.py
│
├── tests/
│   ├── manual/
│   │   ├── test_ai_review.py
│   │   ├── test_code_parser.py
│   │   ├── test_diff_mapping.py
│   │   ├── test_fetch_pr.py
│   │   ├── test_github_auth.py
│   │   ├── test_pr_analysis.py
│   │   ├── test_pr_schema.py
│   │   ├── test_publish_review.py
│   │   └── test_review_pipeline.py
│   │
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
│
├── .env
├── .gitignore
├── README.md
├── pytest.ini
├── requirements.txt
├── requirements-dev.txt
└── webhook_state.db
```

The `.env`, private key, and SQLite database are local runtime files and should not be committed to GitHub.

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

For normal application use:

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

GITHUB_WEBHOOK_SECRET=your_webhook_secret

GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.1-flash-lite
```

Replace the placeholder values with your own credentials.

### 5. Configure the GitHub App

Create a GitHub App and configure:

- Generate and download its private key.
- Set the webhook URL to your Smee endpoint.
- Configure the webhook secret.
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

Install the Smee client:

```bash
npm install -g smee-client
```

Start forwarding webhook events to the local FastAPI server:

```bash
smee --url YOUR_SMEE_URL --target http://localhost:8000/webhook
```

### 7. Start the application

In another terminal, start the FastAPI server:

```bash
uvicorn app.webhook:app --host 0.0.0.0 --port 8000
```

The application is now ready to receive GitHub webhook events.

## How It Works

1. A developer opens, reopens, or updates a pull request.
2. GitHub sends a webhook event to the configured endpoint.
3. FastAPI verifies the webhook signature.
4. SQLite checks whether the delivery or commit has already been processed.
5. The review pipeline retrieves pull request information and changed files.
6. Changed code is sent to Gemini for analysis.
7. AI-generated findings are validated using Pydantic.
8. Findings are filtered to ensure comments apply to changed lines.
9. The review publisher submits inline comments to GitHub.
10. SQLite records the review status to prevent duplicate processing.

## Running Tests

The project includes an automated pytest suite covering schemas, code parsing, diff analysis, GitHub integration, AI review logic, review publishing, and webhook processing.

### Run all automated tests

```bash
python -m pytest -v
```

### Run tests with coverage

```bash
python -m pytest --cov=app --cov-report=term-missing
```

### Run a specific test module

```bash
python -m pytest tests/test_ai_reviewer.py -v
```

The automated tests mock external Gemini and GitHub API calls, allowing the core application logic to be tested without making real API requests.

The project also includes manual integration scripts under `tests/manual/`. These exercise individual components and may require valid GitHub and Gemini credentials.

For example:

```bash
python -m tests.manual.test_github_auth
python -m tests.manual.test_fetch_pr
python -m tests.manual.test_diff_mapping
python -m tests.manual.test_review_pipeline
python -m tests.manual.test_publish_review
```

## Current Testing Status

- **Automated tests:** 63 passing
- **Overall code coverage:** 94%
- **AI reviewer coverage:** 100%
- **GitHub authentication coverage:** 100%
- **GitHub PR service coverage:** 100%

## Current Limitations

- The current implementation focuses on Python code reviews.
- Webhook forwarding uses Smee.io for local development.
- SQLite provides persistent state for a single local application instance.
- Stale processing recovery is triggered when an event is redelivered; it is not an independent background job scheduler.
- The application has not yet been hardened for production-scale deployment.

## Future Improvements

- Support for additional programming languages.
- Improved review prioritization and confidence scoring.
- Background job queue and more robust retry mechanisms.
- Deployment to a cloud environment.
- Review analytics and reporting dashboard.

## Author

**Aditya Pandey**

GitHub: [AdityaPandey2004](https://github.com/AdityaPandey2004)