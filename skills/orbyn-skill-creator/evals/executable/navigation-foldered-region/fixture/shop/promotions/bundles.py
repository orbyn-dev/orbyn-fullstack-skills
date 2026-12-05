"""Bundle suggestions shown in the cart."""

BUNDLES = [
    {'name': 'Desk set', 'skus': {'lamp', 'book'}, 'percent': 10},
    {'name': 'Outfit', 'skus': {'tee', 'cap'}, 'percent': 5},
]


def matching_bundles(skus):
    skus = set(skus)
    return [b['name'] for b in BUNDLES if b['skus'] <= skus]


def missing_for_bundle(skus, name):
    for bundle in BUNDLES:
        if bundle['name'] == name:
            return sorted(bundle['skus'] - set(skus))
    raise KeyError(f'unknown bundle: {name}')
