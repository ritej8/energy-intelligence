# EnergyGuard

EnergyGuard détecte des anomalies de consommation, les regroupe en incidents et
propose des explications IA appuyées par des sources documentaires. Le projet
comprend une API FastAPI, une interface Angular, PostgreSQL et un index RAG local.

## Prérequis

- Docker Desktop
- Une clé Gemini pour générer de nouvelles explications (facultative pour consulter les données)

Le backend utilise Python 3.12 et le frontend Node 22 dans ses images : Python et
Node ne sont pas nécessaires sur la machine hôte pour le déploiement Docker.

## Configuration initiale

Depuis la racine du dépôt, dans PowerShell, créez `.env` une seule fois :

```powershell
Copy-Item .env.example .env
```

Ajoutez `GEMINI_API_KEY` dans `.env` si vous voulez générer des explications.
Ne publiez jamais ce fichier. S’il existe déjà, ne le remplacez pas.

## Premier démarrage et import des données

Construisez et démarrez la base, les migrations, l’API et l’interface :

```powershell
docker compose up --build -d
docker compose ps
```

Si la base est neuve, importez une seule fois l’export Phase 3. Les données de
`data/phase3/` doivent être présentes localement :

Compose utilise une base applicative séparée nommée `energyguard_app`. Une
ancienne base locale `energyguard` reste intacte ; ses données ne sont pas
transférées automatiquement.

```powershell
docker compose run --rm api python -m backend.app.ingestion.cli --label phase3-2026-11 `
  --events data/phase3/events.parquet `
  --incidents data/phase3/incidents.parquet `
  --evidence data/phase3/evidence.jsonl `
  --readings data/phase3/building_timeseries.parquet `
  --buildings data/phase3/buildings.parquet `
  --rules data/phase3/rules.json
```

N’importez pas les données à chaque lancement. N’utilisez `--replace` que si vous
souhaitez réellement remplacer un export portant le même label.

L’index RAG existant est lu depuis `data/chroma/`. Pour le reconstruire après
avoir fourni les PDF référencés dans `corpus/sources.csv`, lancez :

```powershell
docker compose run --rm api python scripts/ingest_corpus.py
```

Les dossiers `data/` et `corpus/raw/` sont des données locales ignorées par Git.
Sans index RAG, l’API reste utilisable, mais les explications seront sans sources documentaires.

## Démarrage quotidien

À la racine du dépôt :

```powershell
docker compose up -d
```

L’API et le frontend redémarrent automatiquement après le démarrage de Docker
Desktop. Pour reconstruire les images après une modification de code :

```powershell
docker compose up --build -d
```

Ouvrez <http://localhost:4200>. L’API est disponible à
<http://localhost:8000>, sa documentation à <http://localhost:8000/docs> et son
endpoint de santé à <http://localhost:8000/api/v1/health>. Les ports sont liés
à `127.0.0.1` : les services ne sont pas exposés directement au réseau.

Pour consulter les logs :

```powershell
docker compose logs -f api frontend
```

Arrêtez les services sans supprimer les données :

```powershell
docker compose down
```

N’utilisez pas `docker compose down -v` sauf si vous souhaitez également
supprimer la base de données.

## Vérifications

```powershell
python scripts/check_setup.py
```

Tests backend (installation locale des dépendances Python requise) :

```powershell
pytest
```

Tests et build frontend :

```powershell
Set-Location frontend
npm test
npm run build
```

Les tests de contrat frontend utilisent la vraie API uniquement si `API_URL` est
définie :

```powershell
$env:API_URL = "http://localhost:8000/api/v1"
npm test
```

Pour plus de détails, voir [le guide backend](README-backend.md),
[le guide frontend](README-frontend.md) et la [référence API](docs/API_REFERENCE.md).
