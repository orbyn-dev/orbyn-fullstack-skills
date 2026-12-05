"""Which carrier ships an order, and its delivery estimate."""

CARRIERS = {
    'domestic': [('PostLocal', 3000, 3), ('FreightCo', None, 5)],
    'eu': [('EuroParcel', 2000, 6), ('FreightCo', None, 9)],
    'export': [('WorldMail', 2000, 12), ('FreightCo', None, 15)],
}


def pick_carrier(region, weight_g):
    """First carrier whose weight limit fits, with its delivery days."""
    for name, max_weight, days in CARRIERS[region]:
        if max_weight is None or weight_g <= max_weight:
            return {'carrier': name, 'days': days}
    raise ValueError('no carrier for this parcel')


def tracking_code(order_id, carrier):
    return f'{carrier[:2].upper()}{order_id:06d}'
