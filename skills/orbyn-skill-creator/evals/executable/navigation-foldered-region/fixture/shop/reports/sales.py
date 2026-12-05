"""Sales reports."""

from ..money import format_money
from ..orders import ORDERS


def revenue():
    return sum(o['grand_total'] for o in ORDERS if o['status'] == 'paid')


def units_by_product():
    units = {}
    for order in ORDERS:
        if order['status'] != 'paid':
            continue
        for sku, quantity, _price in order['lines']:
            units[sku] = units.get(sku, 0) + quantity
    return dict(sorted(units.items()))


def summary():
    paid = [o for o in ORDERS if o['status'] == 'paid']
    return f'{len(paid)} paid orders, revenue {format_money(revenue())}'
