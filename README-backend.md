# EnergyGuard — guide technique du backend

Ce document décrit l’API, les migrations, l’import Phase 3 et les explications IA/RAG.
Les étapes à jour pour installer et démarrer l’ensemble du projet se trouvent dans
[`README.md`](README.md). Les mentions de « tranches » ci-dessous sont des notes
historiques de développement, pas des instructions de copie ou de remplacement de fichiers.

- **Référence complète de l'API** (paramètres, types, contraintes, champs des réponses, codes d'erreur) : `docs/API_REFERENCE.md`,
  générée depuis l'application (`python scripts/api_reference.py`). Version interactive : http://localhost:8000/docs
- **Erreurs** : toujours `{"code", "message", "details"}` ; codes : `not_found`, `validation_error`, `no_active_run`,
  `llm_not_configured`, `database_unavailable`, `internal_error`, `method_not_allowed`.
- **Démarrer** : `docker compose up -d db`, `alembic upgrade head`, import des données, `uvicorn backend.app.main:app --reload`.
- **Vérifier l'installation** : `python scripts\check_setup.py`.
- **Tests** : `pytest tests/api` (147 tests ; base de test dédiée, voir plus bas).
- **/docs lent ?** Le serveur répond en moins de 1 ms ; la page Swagger charge ses scripts depuis un CDN (internet). Teste
  `http://localhost:8000/openapi.json` (servi par l'API seule) : s'il est rapide, la lenteur vient du chargement du CDN.
- **Séries longues** : pour un graphique sur toute l'année, utilise `resolution=daily` ; `hourly` avec `start` et `end`.

# EnergyGuard — backend, tranche 3 : schéma PostgreSQL géré par Alembic

Cette tranche remplace `init_db --drop` (qui vidait la base) par des **migrations versionnées**. Elle s'ajoute aux
tranches 1 et 2 (import Phase 3, API de lecture, explications LLM + sources RAG) : copie le contenu par-dessus la racine
de `energy-intelligence/`. `backend/llm/` et `backend/rag/` existants ne sont pas modifiés ; `backend/app/db/init_db.py`
**disparaît** (supprime-le s'il reste chez toi). 96 tests passent (PostgreSQL réel).

## Base de données : migrations Alembic

Le schéma n'est plus jamais créé par le code ni par `drop_all` : **seul Alembic le crée et le modifie**.
L'adresse de la base vient de `DATABASE_URL` (variable d'environnement ou `.env`), pas d'un fichier de configuration.

```powershell
docker compose up -d db
pip install -r requirements-api.txt     # alembic est maintenant listé
alembic upgrade head                    # crée ou met à jour les tables (jamais destructif)
alembic current                         # doit afficher: 0001 (head)
alembic history                         # liste des migrations
alembic check                           # vérifie que models.py et les migrations sont identiques
```
Puis l'import des données (étape séparée : une migration ne charge aucune donnée), comme avant :
`python -m backend.app.ingestion.cli --label ... --replace`. L'import et `/health` refusent une base dont le schéma
n'est pas à jour et indiquent la commande à lancer (`alembic upgrade head`).

### Ta base actuelle (créée avec l'ancien `init_db`)

Elle n'a pas de table `alembic_version`, donc `alembic upgrade head` échouerait (« relation already exists »).
**Sans rien supprimer**, le plus simple est de créer une base neuve à côté :
```powershell
docker compose exec db psql -U energyguard -c "CREATE DATABASE energyguard_v2"
```
Dans `.env`, change `DATABASE_URL=...@localhost:5432/energyguard_v2`, puis `alembic upgrade head` et l'import (30 s).
L'ancienne base reste intacte ; tu la supprimeras toi-même quand tu n'en auras plus besoin.
Si la base de test n'existe pas non plus : `docker compose exec db psql -U energyguard -c "CREATE DATABASE energyguard_test"`.

### Modifier le schéma plus tard

1. Modifier `backend/app/db/models.py`.
2. `alembic revision --autogenerate -m "description"`, puis **relire** le fichier créé dans
   `backend/app/db/migrations/versions/`.
3. `alembic upgrade head`.
Le test `test_the_migration_matches_the_models_exactly` échoue si on oublie l'étape 2.

### Retour en arrière

`alembic downgrade -1` revient d'une migration. Revenir avant la migration initiale supprime toutes les tables : c'est
**refusé tant qu'elles contiennent des données** (rien n'est modifié). Sur une base de développement, on peut le forcer
avec `ALLOW_DESTRUCTIVE_DOWNGRADE=1` (PowerShell : `$env:ALLOW_DESTRUCTIVE_DOWNGRADE = "1"`).

### Tests

`pytest tests/api` applique les migrations sur la base de test (ce sont elles qu'on teste) et ne supprime rien.
`TEST_DATABASE_URL` doit désigner une base dédiée (son nom contient `test`, et elle diffère de `DATABASE_URL`) ; une base de
test contenant des tables non gérées par Alembic est refusée avec la marche à suivre. Les tests de migration créent chacun
une base vide temporaire et la suppriment ensuite.

## Les 8 tables

| Table | Rôle |
|---|---|
| `pipeline_runs` | un export de la Phase 3 : modèle, seuils, règles, statistiques d'import ; une seule ligne active |
| `buildings` | un bâtiment (site, usage, surface, année, étages) ; survit aux runs |
| `hourly_readings` | une heure mesurée d'un bâtiment pour un run : relevé, médiane 28 jours, attendu, score |
| `incidents` | alerte regroupée par site (n événements, n bâtiments, priorité) |
| `events` | une anomalie sur un bâtiment : valeurs Phase 3, catégories, priorité décomposée en 5 colonnes |
| `event_evidence` | la preuve JSON complète de l'événement, avec version de schéma et empreinte |
| `explanations` | explication LLM d'un événement (statut, contenu, problèmes détectés, jetons, requête RAG) |
| `explanation_sources` | copie figée des passages RAG utilisés (document, page PDF, score, cité ou non) |

## Docker

`docker-compose.yml` démarre PostgreSQL seulement. Les migrations, l’API et le frontend
s’exécutent séparément selon les commandes du guide principal.

# Tranches 1 et 2 (rappel) : import, API, explications

## Ce qui est ajouté

| Route | Rôle |
|---|---|
| `GET /events/{id}/explanation?language=fr` | explication enregistrée, ou `not_generated`. N'appelle jamais le LLM. |
| `POST /events/{id}/explanation?language=fr&force=false` | génère l'explication (jusqu'à ~1 min), l'enregistre. Sans `force`, une explication déjà valide est renvoyée sans nouvel appel. |
| `GET /health` | état de la base, du LLM (configuration seulement, aucun appel) et du RAG (nombre de chunks) |

Réponse : `status` (`not_generated`, `ok`, `ok_with_issues`, `provider_error`, `validation_error`), `content`
(summary, observations, cannot_conclude, checks), `issues` (problèmes détectés par le validateur), `sources` (document,
**page PDF** à partir de 1, score, extrait, `cited`), `retrieval_query`, `retrieval_note`, `facts`.
`facts` (priorité, points, score) vient toujours de la table `events`, jamais du LLM.

## Comment une explication est produite

1. Une requête de recherche est construite à partir de la preuve (`integrations/rag_query.py`) : arrêt sur plusieurs
   bâtiments, relevé constant, consommation hors heures d'occupation, baisse d'un seul bâtiment, écart générique.
   Ce sont des premières versions (celle de l'arrêt multi-bâtiments est ton texte de `test_retrieval.py`) : à ajuster.
2. Le corpus renvoie des passages ; on garde ceux au-dessus de `min_score` dans la limite de `max_context_chars`
   (`config/rag.json`). Ils reçoivent les lettres **[A], [B]…** (des lettres, jamais des chiffres : le validateur
   signale tout nombre absent de la preuve).
3. Le prompt `explain_v2_rag` donne au LLM la preuve, puis les passages, avec l'interdiction de les présenter comme des
   faits sur le bâtiment et d'en reprendre un nombre. Il les cite par leur lettre dans le texte.
4. La réponse passe par ta chaîne existante (JSON, schéma, validateur) ; on lit les lettres citées et on signale une lettre
   inconnue (`unknown_source_reference`). Les sources sont copiées en base (le corpus peut être réingéré plus tard).

## Quand quelque chose tombe en panne

| Situation | Résultat |
|---|---|
| Pas de clé, ou `LLM_ENABLED=false` | `POST` → 503 `No LLM available`. Tout le reste fonctionne. |
| Gemini en surcharge (503) ou autre erreur | `POST` → 200 avec `status: provider_error`. Un nouveau `POST` réessaie, sans `force`. |
| Le LLM répond un JSON invalide | `status: validation_error` |
| Chroma absent, cassé ou rien d'assez pertinent | l'explication est produite **sans sources** (prompt `explain_v1`), `retrieval_note` dit pourquoi |
| Régénération échouée alors qu'une bonne explication existe | la bonne est conservée (la panne est seulement renvoyée) |

## Préparer la démo

```powershell
python -m backend.app.services.pregenerate --top 10 --priority haute
```
Génère les explications des événements les plus graves ; elles restent en base et s'affichent même si Gemini est en
panne le jour de la soutenance. Les événements déjà expliqués sont ignorés.

## Vérification des intégrations IA/RAG

Les tests automatisés utilisent des doublures pour éviter de dépendre d’un appel
payant à Gemini. Pour vérifier l’environnement réel, consultez
`GET /api/v1/health`, puis générez une explication depuis la fiche d’un événement.
Le nombre de chunks dépend de l’index local : il n’est pas fixe. Vérifiez aussi
les champs `retrieval_query`, `sources` et `issues` dans la réponse.
