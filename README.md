# EnergyGuard — Building Energy Anomaly Detection & Intelligence Platform



Building meters produce hourly readings, far too many to check by hand. EnergyGuard flags anomalous hours with a gradient boosting model, groups them into prioritized **events** and **incidents**, and generates **sourced explanations** that separate observed facts from what cannot be concluded.

It is a **decision-support prototype**, not an automatic diagnosis: a flat or collapsed consumption curve can come from a real shutdown, a faulty meter or a data-acquisition issue, and the platform says so explicitly.

## Screenshots

### EnergyGuard Dashboard
![EnergyGuard Dashboard](docs/dashboard.webp)

### AI-Powered Explanation (RAG)
![AI Explanation](docs/ai-explanation.webp)
## Results

**Dataset:** Kaggle LEAD (Gulati & Arjunan, 2022): 1.75M hourly readings, 200 buildings, year 2016. About 2% of rows are anomalous, so a random ranking scores a PR-AUC of roughly 0.02. PR-AUC is the main metric because accuracy is meaningless on such rare events.

**Held-out test (37 buildings never used for training, evaluated once, threshold fixed beforehand):**

| PR-AUC | Precision | Recall | F1 |
| ------ | --------- | ------- | ----- |
| 0.658 | 0.715 | 0.573 | 0.636 |

**Model comparison** (5-fold validation grouped by site, 146 training buildings, same protocol for every model):

| Model | PR-AUC | Precision | Recall | F1 |
| ------------------------------------------------ | --------- | --------- | ------ | ----- |
| Rule: consumption drop (no ML) | 0.466 | 0.904 | 0.425 | 0.579 |
| Rule: z-score | 0.175 | 0.298 | 0.263 | 0.279 |
| Rule: rolling median + MAD | 0.070 | 0.107 | 0.336 | 0.162 |
| Isolation Forest | 0.047 | 0.070 | 0.546 | 0.123 |
| Gradient boosting (with air temperature) | 0.545 | 0.699 | 0.472 | 0.564 |
| LightGBM (no temperature) | 0.545 | 0.712 | 0.471 | 0.567 |
| **Gradient boosting (no temperature, selected)** | **0.551** | 0.698 | 0.486 | 0.573 |

F1 is taken at the F1-optimal threshold on the same out-of-fold scores, so it is slightly optimistic. With a threshold chosen out-of-fold, the selected model reaches precision 0.678, recall 0.479, F1 0.561.

**Why test (0.658) is higher than validation (0.551):** validation is grouped by *site*, so it measures generalization to unseen sites. The test split is by *building*, so its buildings can belong to sites seen during training. Validation is the more conservative figure.

**Decision engine output** on the training buildings (out-of-fold scores): 2,724 events and 1,597 incidents across 13 sites, each with a transparent priority score and structured evidence.

**Replay example** (simulation #1, 12 buildings, 14 days): 4,078 measurements, 93 scores above the threshold, 7 events, 5 incidents.

## Methodology

- **Split by building** (146 train / 37 test) after excluding 17 buildings with more than 30% missing hours.
- **Causal features only (19):** calendar features, lags at 1, 24 and 168 hours, rolling statistics, and the ratio to a rolling median of the previous 28 days. No information from the future is used.
- **Weather dropped:** adding air temperature gave no gain (−0.006 PR-AUC).
- **Causal reference:** replacing an annual median with the 28-day causal median lowered PR-AUC from 0.585 to 0.551, which is the honest figure.
- **Threshold** chosen on out-of-fold scores; the test set is only used for the final model.
- **Decision engine:** hysteresis builds events from hourly scores, events are grouped into site-level incidents, and a rule-based priority score (0 to 9) comes with structured evidence.
- **Explanations:** retrieval over 8 reference documents (ChromaDB) feeds a Gemini prompt that must separate observed facts, sources and "what cannot be concluded".

## Experiments and negative results

| Experiment | Outcome |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| Add `flatline_duration` (hours of identical values) | Recall 0.479 → 0.533, but precision 0.678 → 0.571 and F1 0.561 → 0.551. Not adopted as is. |
| LightGBM instead of HistGradientBoosting | Same performance (0.545 vs 0.551 PR-AUC). |
| Isolation Forest | Barely above random on PR-AUC (≈ 0.05). |
| RAG retrieval | Hit@3 of 50% on 8 questions. Preliminary evaluation. |

## Key Features

- **Energy anomaly detection:** score hourly building consumption with a trained model.
- **Building monitoring:** explore buildings and their consumption indicators.
- **Event investigation:** browse detected anomalies with filtering, sorting and evidence.
- **Incident analysis:** group and investigate abnormal behavior at site level.
- **Historical replay simulations:** reprocess selected periods and buildings at configurable speeds, with pause, resume, stop and progress tracking.
- **AI-powered explanations:** structured explanations for detected events (optional LLM).
- **Document-grounded assistance:** retrieval of reference documents (optional RAG).

## Architecture

```mermaid
flowchart TD
    subgraph Offline["Offline pipeline"]
        A["Kaggle LEAD dataset"] --> B["Cleaning and causal features"]
        B --> C["Gradient boosting model"]
        C --> D["Decision engine: events, incidents, priority, evidence"]
    end

    D --> E["Pipeline exports (Parquet / JSONL)"]
    E --> F["Ingestion CLI"]
    F --> G[("PostgreSQL")]

    H["Angular Frontend"] -->|REST API| I["FastAPI Backend"]
    I --> G

    J["Replay Worker"] --> G
    J --> K["Trained ML Model"]

    I --> L["LLM Gateway"]
    L --> M["Google Gemini API"]

    I --> N["RAG Gateway"]
    N --> O[("ChromaDB")]
    N --> P["Reference Documents"]
```

Anomaly scoring (model and rules) is deterministic and separate from explanation generation, which is the only part that uses a generative model.

### Technology Stack

| Layer | Technologies |
| ---------------- | ------------------------------------------------ |
| Frontend | Angular 22, TypeScript, RxJS, Chart.js |
| Backend | Python 3.12, FastAPI, Pydantic |
| Database | PostgreSQL 16, SQLAlchemy, Alembic |
| Machine Learning | Python, Pandas, NumPy, scikit-learn, Joblib |
| Replay Engine | Python worker, PostgreSQL-backed batch processing |
| LLM Integration | Google Gemini API |
| Retrieval | ChromaDB, PyPDF |
| Infrastructure | Docker, Docker Compose, Nginx |
| Testing | Pytest, Vitest |

## Historical Replay Engine

A PostgreSQL-backed worker replays historical measurements through the trained model. A simulation is defined by a source pipeline run, a group of buildings, a time interval aligned to whole hours and a replay speed.

| Speed | Processing behavior |
| ----- | ------------------- |
| 1× | One simulated hour per batch |
| 5× | Five simulated hours per batch |
| 10× | Ten simulated hours per batch |
| 60× | Sixty simulated hours per batch |

The engine supports timestamp-aligned batches, persistent and resumable progress, pause/resume/stop controls, model artifact and feature-contract validation, and separate storage for simulation scores, events, incidents and skipped measurements. Replay data is kept apart from historical pipeline data.

Pause, resume and worker-restart scenarios were tested without observing duplicates or lost measurements. A crash in the middle of a database transaction has not been tested.

## API

The backend exposes a REST API under `/api/v1`. Interactive documentation is at `/docs` (Swagger UI).

| Resource | Capabilities |
| --------- | ------------------------------------------- |
| Health | API and service health checks |
| Overview | Platform overview and aggregated indicators |
| Buildings | Building data and details |
| Events | Anomaly event listing and investigation |
| Incidents | Site-level incident analysis |
| Explanations | AI-generated explanations |
| Simulations | Historical replay lifecycle and results |

### Simulation Endpoints

| Method | Endpoint | Description |
| ------ | --------------------------- | --------------------------- |
| POST | `/simulations` | Create a simulation |
| GET | `/simulations` | List simulations |
| GET | `/simulations/{id}` | Retrieve state and progress |
| POST | `/simulations/{id}/start` | Start |
| POST | `/simulations/{id}/pause` | Pause |
| POST | `/simulations/{id}/resume` | Resume |
| POST | `/simulations/{id}/stop` | Stop |
| POST | `/simulations/{id}/speed` | Update replay speed |
| GET | `/simulations/{id}/results` | Counters and result counts |
| GET | `/simulations/{id}/events` | Simulated events |
| GET | `/simulations/{id}/incidents` | Simulated incidents |
| GET | `/simulations/{id}/skips` | Skipped measurements |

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
│   └── src/app/{core,features,shared}/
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

- Docker Desktop and Docker Compose, **or** for local development: Python 3.12, Node.js 22, npm 10 and PostgreSQL 16.

### 1. Clone the repository

```bash
git clone https://github.com/ritej8/energy-intelligence.git
cd energy-intelligence
```

### 2. Configure environment variables

**Linux / macOS:**

```bash
cp .env.example .env
```

**Windows CMD:**

```cmd
copy .env.example .env
```

The Gemini API key is optional. LLM explanations need a valid key; the rest of the application works without external LLM access (`LLM_ENABLED=false`). Never commit your `.env` file.

### 3. Provide the data artifacts

The dataset, the trained model and the reference documents are **not** in this repository:

- **Dataset:** download Kaggle LEAD and respect its license. Raw data is not redistributed here.
- **Pipeline exports** under `data/phase3/` (the decision-engine stage is called *Phase 3* in file names and the CLI).
- **Trained model** at `backend/models/modele_final.joblib`. The artifact must match the feature contract expected by the replay engine. Joblib files can execute code when loaded, so only use model files you produced or trust.
- **Reference documents** under `corpus/raw/` if RAG ingestion is needed.

### Synthetic Demo Dataset

A deterministic synthetic dataset can be generated without downloading the full LEAD dataset:

```bash
python scripts/generate_demo_data.py
```

The generator creates five synthetic buildings with 42 days of hourly measurements, including a 35-day historical period and a 7-day replay period. It also generates events, incidents, evidence and rules under `data/demo/`.

This dataset is intended for demonstration and replay workflows. It does not replace the original LEAD dataset or the trained model.

## Running the Application

### Option 1: Docker Compose

```bash
docker compose up --build -d
```

Services: PostgreSQL, database preparation and migrations, replay worker, FastAPI backend, Angular frontend served by Nginx, and RAG ingestion when enabled.

| Service | URL |
| ----------- | -------------------------------------------------------- |
| Frontend | [http://localhost:4200](http://localhost:4200) |
| Backend API | [http://localhost:8000](http://localhost:8000) |
| Swagger UI | [http://localhost:8000/docs](http://localhost:8000/docs) |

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
source .venv/bin/activate          # Windows CMD: .venv\Scripts\activate
python -m pip install -r requirements.txt -r requirements-api.txt -r requirements-rag.txt
python -m alembic upgrade head
uvicorn backend.app.main:app --reload
```

In a second terminal, start the replay worker:

```bash
python -m backend.app.services.replay_worker
```

**Frontend**

```bash
cd frontend
npm ci
npm start
```

The Angular dev server runs at [http://localhost:4200](http://localhost:4200) and proxies `/api` to `http://localhost:8000`.

## Database Initialization and Data Import

Schema creation and data ingestion are separate operations.

```bash
python -m alembic upgrade head
```

**Linux / macOS:**

```bash
python -m backend.app.ingestion.cli --label phase3-2026-11 \
  --events data/phase3/events.parquet \
  --incidents data/phase3/incidents.parquet \
  --evidence data/phase3/evidence.jsonl \
  --readings data/phase3/building_timeseries.parquet \
  --buildings data/phase3/buildings.parquet \
  --rules data/phase3/rules.json --replace
```

**Windows CMD:** use the same command with `^` instead of `\` at the end of each line.

The command validates the input files and reports imported records and warnings.

## Validation and Tests

```bash
python scripts/check_setup.py     # setup diagnostic
pytest                            # backend tests
cd frontend && npm test           # frontend tests
npm run build                     # frontend build
```

<!-- TODO: add a GitHub Actions workflow that runs the tests on each push, then add the build badge at the top -->

## Configuration

| Variable | Purpose |
| ------------------- | ------------------------------- |
| `DATABASE_URL` | PostgreSQL connection string |
| `TEST_DATABASE_URL` | Optional test database connection |
| `CORS_ORIGINS` | Allowed frontend origins |
| `API_PREFIX` | API route prefix |
| `GEMINI_API_KEY` | Gemini API authentication |
| `LLM_ENABLED` | Enable or disable LLM integration |
| `RAG_ENABLED` | Enable or disable RAG integration |

LLM and RAG integrations can be disabled independently.

## Limitations

- **Data:** a single year of public data from one dataset. Sites in the test split also appear in training, so the test figure is more optimistic than the site-grouped validation figure.
- **Short anomalies:** recall is 2.9% for one-hour anomalies, 25.9% for blocks of 2 to 6 hours and 55.0% for blocks over 6 hours. Part of the missed anomalies look normal in level (ratio close to 1) and are not explained by the current features.
- **Labels:** a flat consumption line is not always labelled anomalous, so labels and signal are not fully consistent.
- **Scores** are rankings, not calibrated probabilities.
- **Priorities** come from transparent rules and have not been validated with building operators. The impact on investigation time has not been measured.
- **Explanations** rely on an external API (quota and availability) and on a small preliminary retrieval evaluation. They support a human reviewer and do not establish a physical cause.
- **No live data:** there is no connection to real-time IoT streams; replay simulates progressive arrival of measurements.

## Roadmap

- Leave-one-site-out evaluation.
- Temporal smoothing of scores to detect long, low-contrast anomalies earlier.
- Larger RAG evaluation and graceful fallback when the LLM is unavailable.
- Operator feedback ("real alert / false alert") to validate priority rules.
- Real-time ingestion.

## License

Code license: to be defined. The LEAD dataset and any reference documents keep their own terms and are not distributed with this repository.

## Reference

Gulati, M., & Arjunan, P. (2022). LEAD1.0: A large-scale annotated dataset for energy anomaly detection in commercial buildings. *Energy and Buildings*.
