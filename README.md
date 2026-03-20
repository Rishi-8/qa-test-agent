# browser-use-qa

Production QA testing AI agent for [thegoodbug.com](https://thegoodbug.com) using [browser-use](https://github.com/browser-use/browser-use) and Google Gemini.

The agent uses a headless Chromium browser controlled by an LLM to run end-to-end tests across navigation, functionality, and visual checks — then generates a detailed Markdown report.

## Project Structure

```
browser-use-qa/
├── main.py                          # CLI entry point
├── pyproject.toml
├── .env.example
├── src/
│   ├── config/settings.py           # Pydantic settings
│   ├── agent/qa_agent.py            # QAAgent — runs browser-use tests
│   ├── tests/
│   │   ├── base_test.py             # TestCase + TestResult dataclasses
│   │   └── test_suites/
│   │       ├── navigation_tests.py  # 8 navigation tests
│   │       ├── functional_tests.py  # 8 functional tests
│   │       └── visual_tests.py      # 5 visual/layout tests
│   ├── reporter/report_generator.py # Markdown report builder
│   └── utils/logger.py
└── reports/                         # Generated reports and screenshots
```

## Setup

### 1. Install dependencies

```bash
uv sync
```

### 2. Install Playwright browser

```bash
uvx playwright install chromium
```

### 3. Configure environment

```bash
cp .env.example .env
# Edit .env and add your GOOGLE_API_KEY
```

Get a free Gemini API key at [aistudio.google.com](https://aistudio.google.com/app/apikey).

## Usage

### Run all tests

```bash
python main.py
```

### Run specific suites

```bash
python main.py --suites navigation
python main.py --suites navigation functional
python main.py --suites navigation functional visual
```

### Visible browser (for debugging)

```bash
python main.py --no-headless
```

### Custom report name

```bash
python main.py --report-name sprint_12_qa
```

## Output

Reports are saved to `reports/qa_report_YYYY-MM-DD_HH-MM.md` with:
- Pass/fail summary table
- Per-category results with agent findings
- Screenshots embedded from `reports/screenshots/`
- Issues section listing all failures

## Test Suites

| Suite | Tests | Coverage |
|-------|-------|----------|
| Navigation | 8 | Homepage, nav links, 404 checks, footer, page titles |
| Functional | 8 | Forms, CTA buttons, products, cart, search, mobile menu |
| Visual | 5 | Images, hero section, text, mobile layout, social links |

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `GOOGLE_API_KEY` | required | Google Gemini API key |
| `TARGET_URL` | `https://thegoodbug.com` | Website to test |
| `GEMINI_MODEL` | `gemini-2.0-flash` | Gemini model |
| `HEADLESS` | `true` | Run browser headlessly |
| `MAX_STEPS_PER_TEST` | `30` | Max agent steps per test |
| `REPORTS_DIR` | `reports` | Output directory |
