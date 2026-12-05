"""Stock levels and reservations."""

STOCK = {'mug': 40, 'tee': 25, 'cap': 30, 'lamp': 5, 'book': 100}


def in_stock(sku, quantity=1):
    return STOCK.get(sku, 0) >= quantity


def reserve(sku, quantity):
    if not in_stock(sku, quantity):
        raise ValueError(f'not enough stock for {sku}')
    STOCK[sku] -= quantity


def release(sku, quantity):
    STOCK[sku] = STOCK.get(sku, 0) + quantity
