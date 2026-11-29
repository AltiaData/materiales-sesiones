"""Incomplete exercise: optimize nightly room allocation with a block booking."""


def allocate_rooms(capacity):
    """Return {group, direct, ota, net_usd}; net_usd must be a Decimal.

    Group: either 0 or exactly 6 rooms, paying 800 USD total, no commission.
    Direct: 0..8 rooms at 140 USD each, no commission.
    OTA: 0..10 rooms at 130 USD each, 12% commission on OTA revenue only.
    Never exceed capacity. Maximize net revenue; prefer fewer OTA rooms on ties,
    then fewer group rooms. Reject negative/non-integer capacity (including bool).
    """
    raise NotImplementedError('Implement an exact allocation using the standard library')
