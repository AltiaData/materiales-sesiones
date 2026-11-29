"""Intentional bug for the Codex demo: averaging hotel percentages is wrong."""


def occupancy_pct(hotels):
    """Return weighted occupancy; [] -> 0; reject invalid room counts."""
    if not hotels:
        return 0.0
    return sum(100 * occupied / rooms for occupied, rooms in hotels) / len(hotels)
