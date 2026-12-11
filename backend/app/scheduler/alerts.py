"""Suivi d'état pour les alertes batteries (injoignable, compteur à pince).

Logique pure, sans I/O : le job de monitoring lui passe chaque relevé et
reçoit en retour les événements à notifier. Une alerte n'est envoyée qu'une
fois par incident, puis un message de retour quand la situation redevient
normale.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class AlertEvent(StrEnum):
    """Événements à notifier."""

    UNREACHABLE = "unreachable"
    REACHABLE_AGAIN = "reachable_again"
    CT_LOST = "ct_lost"
    CT_RESTORED = "ct_restored"


# Relevés en échec consécutifs avant alerte (≈ 45 min avec un relevé / 15 min).
UNREACHABLE_AFTER_FAILURES = 3
# Relevés consécutifs avec ct_state = 0 avant alerte (≈ 30 min).
CT_LOST_AFTER_READINGS = 2


@dataclass
class _BatteryState:
    failures: int = 0
    unreachable_alerted: bool = False
    first_failure_at: datetime | None = None
    ct_lost_readings: int = 0
    ct_alerted: bool = False


@dataclass
class BatteryAlertTracker:
    """Mémorise l'état de chaque batterie entre deux relevés."""

    unreachable_after: int = UNREACHABLE_AFTER_FAILURES
    ct_lost_after: int = CT_LOST_AFTER_READINGS
    _states: dict[int, _BatteryState] = field(default_factory=dict)

    def _state(self, battery_id: int) -> _BatteryState:
        return self._states.setdefault(battery_id, _BatteryState())

    def record_reachability(
        self, battery_id: int, reachable: bool, now: datetime | None = None
    ) -> AlertEvent | None:
        """Enregistre si la batterie a répondu au relevé.

        Returns:
            UNREACHABLE au seuil d'échecs, REACHABLE_AGAIN au retour après
            alerte, sinon None.
        """
        state = self._state(battery_id)
        if reachable:
            was_alerted = state.unreachable_alerted
            state.failures = 0
            state.first_failure_at = None
            state.unreachable_alerted = False
            return AlertEvent.REACHABLE_AGAIN if was_alerted else None

        state.failures += 1
        if state.first_failure_at is None:
            state.first_failure_at = now or datetime.now()
        if state.failures >= self.unreachable_after and not state.unreachable_alerted:
            state.unreachable_alerted = True
            return AlertEvent.UNREACHABLE
        return None

    def record_ct_state(
        self, battery_id: int, ct_state: int | None
    ) -> AlertEvent | None:
        """Enregistre l'état du compteur à pince vu par la batterie.

        ``None`` (valeur inconnue, batterie muette) ne change rien.

        Returns:
            CT_LOST au seuil de relevés déconnectés, CT_RESTORED au retour
            après alerte, sinon None.
        """
        if ct_state is None:
            return None
        state = self._state(battery_id)
        if ct_state != 0:
            was_alerted = state.ct_alerted
            state.ct_lost_readings = 0
            state.ct_alerted = False
            return AlertEvent.CT_RESTORED if was_alerted else None

        state.ct_lost_readings += 1
        if state.ct_lost_readings >= self.ct_lost_after and not state.ct_alerted:
            state.ct_alerted = True
            return AlertEvent.CT_LOST
        return None

    def first_failure_at(self, battery_id: int) -> datetime | None:
        """Heure du premier échec de la série en cours."""
        return self._state(battery_id).first_failure_at

    def problems(self) -> dict[int, list[str]]:
        """Problèmes en cours par batterie (pour un résumé)."""
        result: dict[int, list[str]] = {}
        for battery_id, state in self._states.items():
            issues = []
            if state.unreachable_alerted:
                issues.append("injoignable")
            if state.ct_alerted:
                issues.append("compteur à pince déconnecté")
            if issues:
                result[battery_id] = issues
        return result


# Instance partagée par les jobs (état en mémoire, remis à zéro au redémarrage).
alert_tracker = BatteryAlertTracker()
