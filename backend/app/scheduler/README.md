# Scheduler - Planification des batteries

## Vue d'ensemble

Le système de planification utilise APScheduler avec persistance PostgreSQL pour gérer automatiquement les modes des batteries Marstek.

## Jobs programmés

### 1. `job_switch_to_auto` - 6h00
- **Fréquence** : Tous les jours à 6h00
- **Action** : Passe toutes les batteries en mode AUTO
- **Trigger** : Cron (6:00)

### 2. `job_switch_to_manual_night` - 22h00
- **Fréquence** : Tous les jours à 22h00
- **Action** : précharge Passive / UPS si demain est rouge Tempo ; sinon passe en Manual 0 W (22h-6h, pas de décharge) si `NIGHT_BLOCK_DISCHARGE=true` (défaut), ou conserve Auto si `false`
- **Trigger** : Cron (22:00)

### 3. `job_check_tempo_tomorrow` - 12h30
- **Fréquence** : Tous les jours à 12h30
- **Action** : Vérifie si le lendemain est un jour rouge Tempo et envoie une notification seule
- **Trigger** : Cron (12:30)

### 4. `job_monitor_batteries` - Toutes les 15 minutes
- **Fréquence** : `MONITOR_INTERVAL_MINUTES` (15 par défaut). Volontairement large : l'API locale perturbe la liaison batterie ↔ compteur à pince (CT002/CT003).
- **Action** : relève chaque batterie (Bat.GetStatus, ES.GetStatus, ES.GetMode, EM.GetStatus, une seule tentative chacune), met à jour `last_seen_at` uniquement si la batterie a répondu, enregistre en TimescaleDB et envoie les alertes :
  - batterie injoignable après 3 relevés en échec (≈ 45 min), puis message de retour ;
  - compteur à pince déconnecté (`ct_state = 0`) sur 2 relevés (≈ 30 min), puis message de retour ;
  - mention « jour rouge Tempo » si aujourd'hui ou demain est rouge ;
  - batterie pleine (une fois par jour).
- **Trigger** : Interval

### 5. `job_verify_auto_mode` - 6h15
- **Action** : relit le mode de chaque batterie ; si une n'est pas en Auto, la rebascule et prévient.
- **Trigger** : Cron (6:15)

### Vérification des bascules
Chaque changement de mode (6h, 22h, précharge Tempo) relit le mode (ES.GetMode) 20 s après la commande. Une batterie dont le mode relu ne correspond pas est réessayée seule (3 tentatives, 60 s d'écart). Si la relecture est impossible, le résultat de la commande fait foi.

## Persistance

Les états d'alerte sont en mémoire (remis à zéro au redémarrage). Les jobs sont persistés dans PostgreSQL via `SQLAlchemyJobStore` :
- Table : `apscheduler_jobs`
- Survit aux redémarrages de l'application
- Les jobs en retard sont exécutés au démarrage (misfire_grace_time: 5 minutes)

## Configuration

Les paramètres du scheduler sont dans `app.config.SchedulerSettings` :
- `timezone` : Europe/Paris (par défaut)
- `max_workers` : 4 (par défaut)
- `auto_mode_start_hour` : 6
- `auto_mode_end_hour` : 22
- `manual_mode_start_hour` / `manual_mode_end_hour` : conservés pour compatibilité (la plage Manual est fixée à 22:00-06:00)
- `night_block_discharge` (`NIGHT_BLOCK_DISCHARGE`) : `true` par défaut, bloque la décharge la nuit

## Utilisation

Le scheduler est automatiquement initialisé et démarré au démarrage de FastAPI via `app/main.py`.

### Démarrer manuellement

```python
from app.scheduler import init_scheduler, start_scheduler

scheduler = init_scheduler()
start_scheduler()
```

### Arrêter proprement

```python
from app.scheduler import shutdown_scheduler

await shutdown_scheduler()
```

## Logs

Tous les jobs utilisent structlog pour un logging structuré :
- `scheduled_job_started` : Début d'un job
- `scheduled_job_completed` : Fin réussie d'un job
- `scheduled_job_failed` : Échec d'un job

## Gestion d'erreurs

- Chaque job gère ses propres erreurs
- Les échecs sont loggés mais n'empêchent pas les autres jobs
- Les jobs en retard sont exécutés au démarrage (coalesce=True)

