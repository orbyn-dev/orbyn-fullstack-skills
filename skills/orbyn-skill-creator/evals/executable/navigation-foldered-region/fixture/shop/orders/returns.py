"""Return window rules."""

from .history import find_order

RETURN_DAYS = {'domestic': 30, 'eu': 14, 'export': 30}
FINAL_SALE = {'book'}


def can_return(order_id, sku, days_since_delivery, region):
    order = find_order(order_id)
    if order['status'] != 'paid':
        return False
    if sku in FINAL_SALE or sku not in {line[0] for line in order['lines']}:
        return False
    return days_since_delivery <= RETURN_DAYS[region]
