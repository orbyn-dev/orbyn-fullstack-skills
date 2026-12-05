"""Turn a cart into an order."""

from ..catalog import reserve
from ..customers import loyalty_tier, record_spend
from ..pricing import normalise_code, order_totals
from ..shipping import shipping_for
from .history import ORDERS


def checkout(cart, customer, code=None):
    if cart.is_empty():
        raise ValueError('cart is empty')
    lines = cart.lines()
    region = customer['region']
    totals = order_totals(lines, code, loyalty_tier(customer), region)
    shipping = shipping_for(region, cart.weight_g(), totals['total'])
    for sku, quantity, _price in lines:
        reserve(sku, quantity)
    order = {'id': len(ORDERS) + 1, 'email': customer['email'], 'lines': lines, 'code': normalise_code(code),
             'region': region, 'shipping': shipping, 'status': 'paid', **totals}
    order['grand_total'] = totals['total'] + shipping
    ORDERS.append(order)
    record_spend(customer, order['grand_total'])
    return order
