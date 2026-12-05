"""Order totals: subtotal, discount, loyalty, tax."""

from ..money import percent_of
from .discounts import discount_for
from .tax import tax_for

LOYALTY_PERCENT = {'standard': 0, 'silver': 2, 'gold': 5}


def line_total(quantity, unit_price):
    return quantity * unit_price


def order_totals(lines, code=None, tier='standard', region='domestic'):
    """Totals in cents for (sku, quantity, unit price) lines."""
    subtotal = 0
    discount = 0
    for _sku, quantity, unit_price in lines:
        subtotal += line_total(quantity, unit_price)
        if code:
            discount += discount_for(code, subtotal)
    discount = min(discount, subtotal)
    after_code = subtotal - discount
    loyalty = percent_of(after_code, LOYALTY_PERCENT[tier])
    taxable = after_code - loyalty
    tax = tax_for(region, taxable)
    return {'subtotal': subtotal, 'discount': discount, 'loyalty': loyalty, 'tax': tax,
            'total': taxable + tax}
