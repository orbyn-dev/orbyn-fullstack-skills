"""Product catalogue."""

PRODUCTS = {
    'mug': {'name': 'Coffee mug', 'price': 1200, 'weight_g': 350, 'category': 'kitchen'},
    'tee': {'name': 'T-shirt', 'price': 2000, 'weight_g': 200, 'category': 'clothing'},
    'cap': {'name': 'Cap', 'price': 1500, 'weight_g': 120, 'category': 'clothing'},
    'lamp': {'name': 'Desk lamp', 'price': 4500, 'weight_g': 1400, 'category': 'home'},
    'book': {'name': 'Notebook', 'price': 800, 'weight_g': 300, 'category': 'office'},
}


def get_product(sku):
    if sku not in PRODUCTS:
        raise KeyError(f'unknown product: {sku}')
    return PRODUCTS[sku]


def search_products(text):
    text = text.lower()
    return sorted(sku for sku, p in PRODUCTS.items() if text in p['name'].lower() or text == p['category'])
