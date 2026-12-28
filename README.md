# EnergyGuard — Energy Anomaly Detection & Intelligence Platform

EnergyGuard is an energy monitoring and anomaly intelligence platform designed to detect unusual consumption patterns, investigate abnormal behavior across buildings, and support evidence-based analysis.

The platform combines a machine learning pipeline, a FastAPI backend, an Angular dashboard, PostgreSQL persistence, historical replay simulations, and optional LLM-powered explanations with Retrieval-Augmented Generation (RAG).
## Screenshots

### EnergyGuard Dashboard
![EnergyGuard Dashboard](docs/dashboard.webp)

### AI-Powered Explanation (RAG)
![AI Explanation](docs/ai-explanation.webp)
## Key Features

- **Energy anomaly detection:** Analyze hourly building consumption using a trained machine learning model.
- **Building monitoring:** Explore buildings and their consumption indicators.
- **Event investigation:** Browse detected anomalies with filtering, sorting, and detailed evidence.
- **Incident analysis:** Group and investigate abnormal behavior at the site level.
- **Historical replay simulations:** Reprocess selected historical periods and buildings at configurable speeds.
- **Simulation controls:** Start, pause, resume, stop, and adjust replay speed.
- **Progress tracking:** Monitor processed measurements, scored measurements, skipped measurements, and detected anomalies.
- **AI-powered explanations:** Generate structured explanations for detected events using an optional LLM integration.
- **Document-grounded assistance:** Retrieve relevant technical reference documents through an optional RAG pipeline.

## Architecture

```mermaid
flowchart TD
    A["Historical Phase 3 Exports"] --> B["Ingestion CLI"]
    B --> C[("PostgreSQL")]

    D["Angular Frontend"] -->|REST API| E["FastAPI Backend"]
    E --> C

    F["Replay Worker"] --> C
    F --> G["Trained ML Model"]

    E --> H["LLM Gateway"]
    H --> I["Google Gemini API"]

    E --> J["RAG Gateway"]
    J --> K[("ChromaDB")]
    J --> L["Reference Documents"]
```

### Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | Angular 22, TypeScript, RxJS, Chart.js |
| Backend | Python 3.12, FastAPI, Pydantic |
| Database | PostgreSQL 16, SQLAlchemy, Alembic |
| Machine Learning | Python, Pandas, NumPy, Scikit-learn, Joblib |
| Replay Engine | Python worker, PostgreSQL-backed batch processing |
| LLM Integration | Google Gemini API |
| Retrieval | ChromaDB, PyPDF |
| Infrastructure | Docker, Docker Compose, Nginx |
| Testing | Pytest, Vitest |

## Historical Replay Engine

EnergyGuard includes a PostgreSQL-backed replay worker that processes historical energy measurements using the trained anomaly detection model.

A simulation can be configured with:

- A source pipeline run.
- A selected group of buildings.
- A historical time interval aligned to whole hours.
- A configurable replay speed.

### Supported Replay Speeds

| Speed | Processing behavior |
|---|---|
| 1× | One simulated hour per batch |
| 5× | Five simulated hours per batch |
| 10× | Ten simulated hours per batch |
| 60× | Sixty simulated hours per batch |

The replay engine supports:

- Timestamp-aligned batch processing.
- Persistent progress tracking and resumable execution.
- Pause, resume, and stop controls.
- Model artifact and feature-contract validation.
- Separate storage for simulation scores, events, incidents, and skipped measurements.
- Aggregation of simulation results after successful completion.

Replay data is stored separately from historical pipeline data.

## API

The backend exposes a REST API under `/api/v1`.

Interactive API documentation is available through FastAPI Swagger UI at `/docs`.

### Main Endpoint Groups

| Resource | Capabilities |
|---|---|
| Health | API and service health checks |
| Overview | Platform overview and aggregated indicators |
| Buildings | Building data and details |
| Events | Anomaly event listing and investigation |
| Incidents | Site-level incident analysis |
| Explanations | AI-generated explanations |
| Simulations | Historical replay lifecycle and results |

### Simulation Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/simulations` | Create a simulation |
| GET | `/simulations` | List simulations |
| GET | `/simulations/{id}` | Retrieve simulation state and progress |
| POST | `/simulations/{id}/start` | Start a simulation |
| POST | `/simulations/{id}/pause` | Pause a simulation |
| POST | `/simulations/{id}/resume` | Resume a simulation |
| POST | `/simulations/{id}/stop` | Stop a simulation |
| POST | `/simulations/{id}/speed` | Update replay speed |
| GET | `/simulations/{id}/results` | Retrieve simulation counters and result counts |
| GET | `/simulations/{id}/events` | Retrieve simulated events |
| GET | `/simulations/{id}/incidents` | Retrieve simulated incidents |
| GET | `/simulations/{id}/skips` | Retrieve skipped measurements |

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
│   └── src/
│       └── app/
│           ├── core/
│           ├── features/
│           └── shared/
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

For the Docker-based setup:

- Docker Desktop
- Docker Compose

For local development:

- Python 3.12
- Node.js 22
- npm 10
- PostgreSQL 16

### 1. Clone the Repository

```bash
git clone https://github.com/ritej8/energy-intelligence.git
cd energy-intelligence
```

### 2. Configure Environment Variables

Create a local environment file:

**Windows CMD:**

```cmd
copy .env.example .env
```

**Linux / macOS:**

```bash
cp .env.example .env
```

Configure the required values in `.env` according to your local environment.

The Gemini API key is optional. LLM-powered explanations require a valid API key, while the core application can operate without external LLM access.

### 3. Provide Required Data Artifacts

The Phase 3 dataset and trained model are not included in the Git repository.

Before running the complete application, provide:

- Phase 3 exports under `data/phase3/`.
- The trained model at `backend/models/modele_final.joblib`.
- Reference documents under `corpus/raw/` if RAG ingestion is required.

The model artifact must match the feature contract expected by the replay engine.

## Running the Application

### Option 1 — Docker Compose

Build and start the services:

```bash
docker compose up --build -d
```

Docker Compose starts the application services, including:

- PostgreSQL.
- Database preparation and migrations.
- Replay worker.
- FastAPI backend.
- Angular frontend served by Nginx.
- RAG ingestion service when enabled.

### Application URLs

| Service | URL |
|---|---|
| Frontend | http://localhost:4200 |
| Backend API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |

Check service status:

```bash
docker compose ps
```

View logs:

```bash
docker compose logs -f api
docker compose logs -f replay-worker
```

Stop the application:

```bash
docker compose down
```

### Option 2 — Local Development

#### Backend

Create and activate a virtual environment:

```bash
python -m venv .venv
```

**Windows CMD:**

```cmd
.venv\Scripts\activate
```

**Linux / macOS:**

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt -r requirements-api.txt -r requirements-rag.txt
```

Apply database migrations:

```bash
python -m alembic upgrade head
```

Start the API:

```bash
uvicorn backend.app.main:app --reload
```

In a separate terminal, start the replay worker:

```bash
python -m backend.app.services.replay_worker
```

#### Frontend

Open another terminal:

```bash
cd frontend
npm ci
npm start
```

The Angular development server runs at:

http://localhost:4200

The development proxy forwards `/api` requests to the local FastAPI server at `http://localhost:8000`.

## Database Initialization and Phase 3 Import

Database schema creation and Phase 3 data ingestion are separate operations.

Apply migrations:

```bash
python -m alembic upgrade head
```

Import the Phase 3 outputs:

```bash
python -m backend.app.ingestion.cli --label phase3-2026-11 ^
  --events data/phase3/events.parquet ^
  --incidents data/phase3/incidents.parquet ^
  --evidence data/phase3/evidence.jsonl ^
  --readings data/phase3/building_timeseries.parquet ^
  --buildings data/phase3/buildings.parquet ^
  --rules data/phase3/rules.json --replace
```

The import command validates the input files and reports imported records and warnings.

## Validation and Tests

Run the setup diagnostic:

```bash
python scripts/check_setup.py
```

Run backend tests:

```bash
pytest
```

Run frontend tests:

```bash
cd frontend
npm test
```

Build the frontend:

```bash
npm run build
```

## Configuration

The main configuration variables include:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `TEST_DATABASE_URL` | Optional test database connection |
| `CORS_ORIGINS` | Allowed frontend origins |
| `API_PREFIX` | API route prefix |
| `GEMINI_API_KEY` | Gemini API authentication |
| `LLM_ENABLED` | Enable or disable LLM integration |
| `RAG_ENABLED` | Enable or disable RAG integration |

LLM and RAG integrations can be disabled independently.

## Current Scope and Limitations

EnergyGuard currently combines:

- Phase 3 anomaly detection outputs.
- A REST API and Angular monitoring interface.
- Historical replay execution with persistent results.
- Optional LLM-based explanations and document retrieval.

The project is designed to keep historical pipeline data separate from replay outputs and to validate model compatibility before inference.

**Data availability:** The original dataset, trained model artifact, and reference documents are not distributed in this repository. They must be provided separately to reproduce the complete workflow.

## License

No license has been specified yet. All rights are reserved by default unless a license is added to the repository.
