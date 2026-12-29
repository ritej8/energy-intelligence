# EnergyGuard — Building Energy Anomaly Detection & Intelligence Platform

EnergyGuard is a decision-support platform for detecting and investigating abnormal energy consumption in buildings.

It uses a gradient boosting model to score hourly meter readings, groups anomalies into events and incidents, and generates evidence-based explanations using Retrieval-Augmented Generation (RAG).

EnergyGuard is a prototype, not an automatic diagnosis system. An abnormal consumption pattern may result from an actual shutdown, a faulty meter, or a data-acquisition issue.

## Screenshots

### EnergyGuard Dashboard

![EnergyGuard Dashboard](docs/dashboard.webp)

### AI-Powered Explanation

![AI Explanation](docs/ai-explanation.webp)

## Results

**Dataset:** Kaggle LEAD (Gulati & Arjunan, 2022), containing approximately 1.75 million hourly readings from 200 buildings.

### Held-out test results

Evaluation on 37 buildings excluded from model training:

| PR-AUC | Precision | Recall | F1 |
|---|---|---|---|
| **0.658** | 0.715 | 0.573 | 0.636 |

### Model comparison

Five-fold validation grouped by site:

| Model | PR-AUC | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| Consumption-drop rule | 0.466 | 0.904 | 0.425 | 0.579 |
| Z-score | 0.175 | 0.298 | 0.263 | 0.279 |
| Rolling median + MAD | 0.070 | 0.107 | 0.336 | 0.162 |
| Isolation Forest | 0.047 | 0.070 | 0.546 | 0.123 |
| Gradient Boosting with temperature | 0.545 | 0.699 | 0.472 | 0.564 |
| LightGBM without temperature | 0.545 | 0.712 | 0.471 | 0.567 |
| **Gradient Boosting without temperature** | **0.551** | **0.698** | **0.486** | **0.573** |

The consumption-drop rule reaches a similar F1 at higher precision; gradient boosting ranks anomalies better (PR-AUC) and generalizes more consistently across site groups.

Precision, recall and F1 are taken at the F1-optimal threshold on the same out-of-fold scores, so they are slightly optimistic.

The test score is higher than the validation score because the test split is grouped by building, while validation is grouped by site. Validation therefore provides a more conservative estimate of generalization to unseen sites.

### Decision engine and replay

- **Historical decision engine:** 2,724 events and 1,597 incidents across 13 sites.
- **Replay example:** 12 buildings over 14 days, producing 4,078 measurements, 93 scores above the threshold, 7 events and 5 incidents.

## Key Features

- **Anomaly detection:** hourly consumption scoring with a trained machine learning model.
- **Building monitoring:** consumption indicators and building-level information.
- **Event investigation:** anomaly filtering, sorting and evidence inspection.
- **Incident analysis:** grouping related events at site level.
- **Historical replay:** configurable simulation speed, pause, resume and stop.
- **AI explanations:** structured explanations for detected events.
- **Document retrieval:** reference-document search through RAG.

## Methodology

- Data split by building, with 146 training buildings and 37 held-out test buildings.
- Exclusion of 17 buildings with more than 30% missing hourly readings.
- Nineteen causal features, including calendar features, lags and rolling statistics.
- A 28-day rolling median used as a historical reference.
- Gradient Boosting selected through grouped cross-validation.
- A threshold selected using out-of-fold predictions.
- A decision engine using hysteresis to create events and group them into incidents.
- Rule-based incident priorities with structured supporting evidence.
- RAG retrieval over eight reference documents for AI-generated explanations.

## Architecture

```mermaid
flowchart TD
    A["Kaggle LEAD Dataset"] --> B["Data Preparation and Feature Engineering"]
    B --> C["Gradient Boosting Model"]
    C --> D["Decision Engine"]
    D --> E["Events, Incidents and Evidence"]
    E --> F["Ingestion CLI"]
    F --> G[("PostgreSQL")]

    H["Angular Frontend"] --> I["FastAPI Backend"]
    I --> G

    J["Replay Worker"] --> G
    J --> C

    I --> K["LLM Gateway"]
    K --> L["Google Gemini API"]

    I --> M["RAG Gateway"]
    M --> N[("ChromaDB")]
    M --> O["Reference Documents"]
```

Anomaly scoring and incident prioritization are separate from generative AI. The LLM is used only for explanations.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | Angular 22, TypeScript, RxJS, Chart.js |
| Backend | Python 3.12, FastAPI, Pydantic |
| Database | PostgreSQL 16, SQLAlchemy, Alembic |
| Machine Learning | Pandas, NumPy, scikit-learn, Joblib |
| Replay Engine | Python worker, PostgreSQL |
| LLM | Google Gemini API |
| RAG | ChromaDB, PyPDF |
| Infrastructure | Docker, Docker Compose, Nginx |
| Testing | Pytest, Vitest |

## Historical Replay Engine

The replay worker progressively processes historical measurements through the trained model.

Supported speeds:

| Speed | Processing |
|---|---|
| 1× | 1 simulated hour per batch |
| 5× | 5 simulated hours per batch |
| 10× | 10 simulated hours per batch |
| 60× | 60 simulated hours per batch |

The engine supports persistent progress, pause/resume/stop controls, model and feature-contract validation, and separate storage for simulation results.

Replay data is isolated from the original historical pipeline data.

## API

The FastAPI backend exposes a REST API under `/api/v1`.

| Resource | Description |
|---|---|
| Health | Service health information |
| Overview | Aggregated platform indicators |
| Buildings | Building data and details |
| Events | Anomaly event investigation |
| Incidents | Site-level incident analysis |
| Explanations | AI-generated explanations |
| Simulations | Historical replay management and results |

Interactive API documentation is available at `/docs`.

## Project Structure

```text
energy-intelligence/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── ingestion/
│   │   ├── integrations/
│   │   └── services/
│   └── models/
├── config/
├── corpus/
├── data/
├── docker/
├── frontend/
│   └── src/app/
├── scripts/
├── src/
├── tests/
├── docker-compose.yml
├── alembic.ini
├── requirements.txt
├── requirements-api.txt
└── requirements-rag.txt
```

## Getting Started

### Prerequisites

- Git.
- Docker Desktop and Docker Compose.
- Python 3.12 to generate the synthetic demo dataset.
- Alternatively, for local development: Node.js 22, npm 10 and PostgreSQL 16.

### 1. Clone the repository

```bash
git clone https://github.com/ritej8/energy-intelligence.git
cd energy-intelligence
```

### 2. Quick Demo (No API Key or Original Dataset)

The synthetic dataset supports dashboard exploration, event and incident investigation, and deterministic demo explanations without an external API key.

The historical replay engine requires a trained model at `backend/models/modele_final.joblib`. Without this model file, the dashboard, events, incidents and explanations remain available, but replay cannot run. The original LEAD-trained model is not included in the repository.

**Step 1 — Configure the environment**

Linux/macOS:

```bash
cp .env.example .env
```

Windows CMD:

```cmd
copy .env.example .env
```

Set these values in `.env`:

```dotenv
LLM_PROVIDER=fake
LLM_ENABLED=true
RAG_ENABLED=false
```

**Step 2 — Generate synthetic data**

```bash
python scripts/generate_demo_data.py
```

**Step 3 — Start the application**

```bash
docker compose up --build -d
```

**Step 4 — Import the synthetic dataset**

The `data/demo/` directory must be mounted into the API container as described in the Docker Compose configuration below.

Run the import inside the API container:

```bash
docker compose exec api python -m backend.app.ingestion.cli --label demo-synthetic --events /app/data/demo/events.parquet --incidents /app/data/demo/incidents.parquet --evidence /app/data/demo/evidence.jsonl --readings /app/data/demo/building_timeseries.parquet --buildings /app/data/demo/buildings.parquet --rules /app/data/demo/rules.json --replace
```

Then open:

http://localhost:4200

The Fake Adapter generates deterministic, structured explanations from event evidence without calling an external LLM. These are demo explanations, not Gemini-generated responses.

**Note:** The quick demo does not include historical replay because the original trained model is not included in the repository.

### 3. Full Setup (with the LEAD dataset)

The original dataset, trained model and reference documents are not included in the repository.

Provide the following artifacts:

- Pipeline exports: `data/phase3/`.
- Trained model: `backend/models/modele_final.joblib`.
- RAG documents: `corpus/raw/` when RAG is enabled.

The decision-engine stage is called Phase 3 in file names and the ingestion CLI.

Use a model artifact compatible with the replay engine's feature contract. Joblib files can execute code when loaded, so only use trusted model files.

## Running the Application

### Option 1: Docker Compose

```bash
docker compose up --build -d
```

Docker Compose starts PostgreSQL, database migrations, the API, replay worker, frontend and RAG ingestion when enabled.

| Service | URL |
|---|---|
| Frontend | http://localhost:4200 |
| Backend API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |

Useful commands:

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f replay-worker
docker compose down
```

### Option 2: Local development

**Backend**

```bash
python -m venv .venv
source .venv/bin/activate
# Windows CMD: .venv\Scripts\activate

python -m pip install -r requirements.txt -r requirements-api.txt -r requirements-rag.txt
python -m alembic upgrade head
uvicorn backend.app.main:app --reload
```

Start the replay worker in another terminal:

```bash
python -m backend.app.services.replay_worker
```

**Frontend**

```bash
cd frontend
npm ci
npm start
```

The frontend runs at http://localhost:4200 and proxies API requests to http://localhost:8000.

## Database Initialization and Data Import

Schema creation and data ingestion are separate operations.

Apply database migrations:

```bash
python -m alembic upgrade head
```

Import the Phase 3 pipeline exports:

```bash
python -m backend.app.ingestion.cli --label phase3-2026-11 --events data/phase3/events.parquet --incidents data/phase3/incidents.parquet --evidence data/phase3/evidence.jsonl --readings data/phase3/building_timeseries.parquet --buildings data/phase3/buildings.parquet --rules data/phase3/rules.json --replace
```

For the synthetic dataset, use the corresponding `data/demo/` paths and a different label, such as `demo-synthetic`:

```bash
python -m backend.app.ingestion.cli --label demo-synthetic --events data/demo/events.parquet --incidents data/demo/incidents.parquet --evidence data/demo/evidence.jsonl --readings data/demo/building_timeseries.parquet --buildings data/demo/buildings.parquet --rules data/demo/rules.json --replace
```

When running with Docker Compose, execute the import inside the API container. Make sure `data/demo/` is mounted in the API service:

```yaml
volumes:
  - ./data/demo:/app/data/demo:ro
```

Then use the container paths:

```bash
docker compose exec api python -m backend.app.ingestion.cli --label demo-synthetic --events /app/data/demo/events.parquet --incidents /app/data/demo/incidents.parquet --evidence /app/data/demo/evidence.jsonl --readings /app/data/demo/building_timeseries.parquet --buildings /app/data/demo/buildings.parquet --rules /app/data/demo/rules.json --replace
```

The CLI validates and imports the supplied files.

Optional arguments:

- `--replace`: replace an existing dataset with the same label.
- `--no-activate`: import without activating the dataset.
- `--database-url`: override the configured database URL.

## Validation and Tests

```bash
python scripts/check_setup.py
pytest
cd frontend && npm test
```

## Configuration

Copy `.env.example` to `.env` and configure the environment variables according to your setup. Never commit `.env` or expose API keys.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL application database |
| `TEST_DATABASE_URL` | Optional test database connection |
| `CORS_ORIGINS` | Allowed frontend origins |
| `LLM_ENABLED` | Enable or disable LLM integration |
| `RAG_ENABLED` | Enable or disable document retrieval |
| `LLM_PROVIDER` | Select the LLM provider |
| `GEMINI_API_KEY` | Gemini API key |

`LLM_PROVIDER` supports three modes:

- `auto`: use Gemini when an API key is configured; otherwise use the local Fake Adapter.
- `gemini`: use Gemini and require a valid API key.
- `fake`: generate deterministic, structured explanations from event evidence without calling an external LLM.

LLM and RAG can be disabled independently.

## Limitations

- The model uses one year of data from a single public dataset.
- Validation on unseen sites is more conservative than the building-level held-out test.
- Short anomalies are difficult to detect: hourly recall is approximately 2.9% for one-hour anomalies, 25.9% for anomalies lasting 2–6 hours, and 55.0% for longer anomalies.
- A flat consumption curve does not always indicate an anomaly.
- Model scores are rankings, not calibrated probabilities.
- Incident priorities are rule-based and have not been validated with building operators.
- RAG evaluation is preliminary and explanations depend on external LLM availability when Gemini is used.
- The platform does not ingest live IoT data; replay simulates progressive data arrival.
- Generated explanations support human investigation and do not establish the physical cause of an anomaly.

## Roadmap

- Evaluate generalization using leave-one-site-out validation.
- Improve detection of short and low-contrast anomalies.
- Expand RAG evaluation and improve fallback behavior.
- Collect operator feedback to refine incident priorities.
- Explore real-time data ingestion.

## License

The code license is to be defined. The LEAD dataset and reference documents remain subject to their respective licenses and terms.

## Reference

Gulati, M., & Arjunan, P. (2022). *LEAD1.0: A large-scale annotated dataset for energy anomaly detection in commercial buildings*. Energy and Buildings.
