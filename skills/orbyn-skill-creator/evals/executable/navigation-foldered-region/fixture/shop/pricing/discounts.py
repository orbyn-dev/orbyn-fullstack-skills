"""Discount codes."""

from ..money import percent_of

DISCOUNT_CODES = {
    'SAVE10': {'kind': 'percent', 'value': 10, 'min_spend': 0},
    'FIVEOFF': {'kind': 'amount', 'value': 500, 'min_spend': 0},
    'BIG15': {'kind': 'percent', 'value': 15, 'min_spend': 10000},
}


def normalise_code(code):
    return code.strip().upper() if code else None


def discount_for(code, subtotal):
    """Cents off for one code on a subtotal; 0 when the code is unknown or the minimum spend is not met."""
    rule = DISCOUNT_CODES.get(normalise_code(code))
    if rule is None or subtotal < rule['min_spend']:
        return 0
    if rule['kind'] == 'percent':
        off = percent_of(subtotal, rule['value'])
    else:
        off = rule['value']
    return min(off, subtotal)
