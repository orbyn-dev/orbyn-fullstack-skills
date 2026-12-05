"""Past orders and refunds."""

from ..catalog import release

ORDERS = []


def orders_for(email):
    return [o for o in ORDERS if o['email'] == email.strip().lower()]


def find_order(order_id):
    for order in ORDERS:
        if order['id'] == order_id:
            return order
    raise KeyError(f'unknown order: {order_id}')


def refund(order_id):
    order = find_order(order_id)
    if order['status'] == 'refunded':
        raise ValueError('order already refunded')
    for sku, quantity, _price in order['lines']:
        release(sku, quantity)
    order['status'] = 'refunded'
    return order['grand_total']
