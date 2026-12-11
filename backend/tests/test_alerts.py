"""Tests du suivi d'alertes batteries."""

from app.scheduler.alerts import AlertEvent, BatteryAlertTracker


def test_unreachable_alert_after_threshold_then_recovery() -> None:
    tracker = BatteryAlertTracker(unreachable_after=3)

    assert tracker.record_reachability(1, False) is None
    assert tracker.record_reachability(1, False) is None
    assert tracker.record_reachability(1, False) == AlertEvent.UNREACHABLE
    # Pas de nouvelle alerte tant que l'incident dure
    assert tracker.record_reachability(1, False) is None
    assert tracker.problems() == {1: ["injoignable"]}

    assert tracker.record_reachability(1, True) == AlertEvent.REACHABLE_AGAIN
    assert tracker.record_reachability(1, True) is None
    assert tracker.problems() == {}


def test_single_failure_then_success_is_silent() -> None:
    tracker = BatteryAlertTracker(unreachable_after=3)

    assert tracker.record_reachability(1, False) is None
    assert tracker.record_reachability(1, True) is None
    assert tracker.first_failure_at(1) is None


def test_batteries_are_tracked_independently() -> None:
    tracker = BatteryAlertTracker(unreachable_after=2)

    tracker.record_reachability(1, False)
    assert tracker.record_reachability(2, False) is None
    assert tracker.record_reachability(1, False) == AlertEvent.UNREACHABLE


def test_ct_lost_after_consecutive_readings_then_restored() -> None:
    tracker = BatteryAlertTracker(ct_lost_after=2)

    assert tracker.record_ct_state(1, 0) is None
    assert tracker.record_ct_state(1, 0) == AlertEvent.CT_LOST
    assert tracker.record_ct_state(1, 0) is None
    assert tracker.problems() == {1: ["compteur à pince déconnecté"]}

    assert tracker.record_ct_state(1, 1) == AlertEvent.CT_RESTORED
    assert tracker.problems() == {}


def test_ct_unknown_state_is_ignored() -> None:
    tracker = BatteryAlertTracker(ct_lost_after=2)

    assert tracker.record_ct_state(1, 0) is None
    assert tracker.record_ct_state(1, None) is None
    assert tracker.record_ct_state(1, 0) == AlertEvent.CT_LOST


def test_ct_flapping_does_not_alert() -> None:
    tracker = BatteryAlertTracker(ct_lost_after=2)

    for state in (0, 1, 0, 1, 0):
        assert tracker.record_ct_state(1, state) is None
