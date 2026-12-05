"""A shopping cart holds product codes and quantities."""

from ..catalog import get_product


class Cart:
    def __init__(self):
        self.items = {}

    def add(self, sku, quantity=1):
        get_product(sku)
        if quantity < 1:
            raise ValueError('quantity must be positive')
        self.items[sku] = self.items.get(sku, 0) + quantity

    def remove(self, sku, quantity=None):
        if sku not in self.items:
            return
        if quantity is None or quantity >= self.items[sku]:
            del self.items[sku]
        else:
            self.items[sku] -= quantity

    def lines(self):
        """(sku, quantity, unit price) for each item, in a stable order."""
        return [(sku, qty, get_product(sku)['price']) for sku, qty in sorted(self.items.items())]

    def weight_g(self):
        return sum(get_product(sku)['weight_g'] * qty for sku, qty in self.items.items())

    def is_empty(self):
        return not self.items
