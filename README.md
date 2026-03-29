# crypto-dashboard

Dashboard web FastAPI pour suivre en temps réel les prix de 5 cryptomonnaies via l'API gratuite CoinGecko, avec historique local SQLite et alertes configurables.

## Fonctionnalités

- Récupération en temps réel des prix de : BTC, ETH, SOL, BNB, ADA
- Dashboard web HTML/JS avec graphiques temps réel
- Historique stocké localement dans SQLite
- Alertes par seuil haut/bas configurables par crypto
- API JSON pour alimenter d'autres outils
- Dockerfile prêt à l'emploi
- Tests unitaires pytest

## Architecture

- `app/main.py` : application FastAPI et routes
- `app/coingecko.py` : client CoinGecko
- `app/storage.py` : persistance SQLite et logique d'alertes
- `templates/` : page HTML
- `static/` : CSS et JavaScript du dashboard
- `tests/` : suite pytest

## Prérequis

- Python 3.11+
- Accès réseau vers `api.coingecko.com`

## Installation locale

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e .
```

## Lancer l'application

```bash
uvicorn app.main:app --reload
```

Puis ouvrir : http://127.0.0.1:8000

## Variables d'environnement

Le projet fonctionne sans configuration supplémentaire, mais tu peux personnaliser le chemin SQLite en instanciant `create_app(db_path=...)` dans ton propre point d'entrée.

## API

- `GET /` : dashboard HTML
- `GET /api/refresh` : récupère les prix live, les stocke et renvoie le snapshot
- `GET /api/prices` : snapshot courant, avec `?refresh=true` pour forcer une mise à jour
- `GET /api/history?symbol=BTC&limit=120` : historique d'une crypto
- `GET /api/alerts` : alertes et seuils
- `GET /api/thresholds` : liste des seuils
- `POST /api/thresholds` : crée ou met à jour un seuil
- `POST /api/alerts/{id}/resolve` : résout une alerte

### Exemple de seuil

```bash
curl -X POST http://127.0.0.1:8000/api/thresholds \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"BTC","lower_threshold":65000,"upper_threshold":70000,"enabled":true}'
```

## Tests

```bash
pytest
```

## Docker

```bash
docker build -t crypto-dashboard .
docker run --rm -p 8000:8000 crypto-dashboard
```

## Limites à connaître

- CoinGecko gratuit peut imposer du throttling.
- Le dashboard interroge l'API toutes les 15 secondes côté navigateur ; si tu pousses plus loin, ajoute un cache serveur ou un scheduler.
- Les graphiques utilisent du polling simple, pas du WebSocket.

## Améliorations possibles

- WebSocket ou SSE pour un vrai push temps réel
- Authentification si le dashboard est exposé publiquement
- Réconciliation automatique des alertes plus avancée
- Docker Compose avec volume persistant dédié
