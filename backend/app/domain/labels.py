"""Label vocabularies shared by the database, the importer and the API.

They mirror src/categories.py and src/priority.py. The API never imports `src/`
(that package needs pandas and lives on the notebook side); a test checks that
the two stay identical.
"""

PRIORITIES = ("faible", "moyenne", "haute")
DUREES = ("ponctuelle", "courte", "soutenue")
FORMES = ("arrêt complet", "chute profonde", "baisse partielle", "pic", "écart modéré", "indéterminée")
PORTEES = ("majorité du site", "plusieurs bâtiments", "propre au bâtiment")
MOMENTS = ("sur plusieurs jours", "week-end", "nuit", "journée de semaine")

PRIORITY_RANK = {"faible": 1, "moyenne": 2, "haute": 3}
RANK_PRIORITY = {rank: label for label, rank in PRIORITY_RANK.items()}
