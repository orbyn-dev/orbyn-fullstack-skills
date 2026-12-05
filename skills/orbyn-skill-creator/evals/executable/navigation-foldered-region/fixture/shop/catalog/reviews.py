"""Product reviews and ratings."""

from .products import get_product

REVIEWS = {}


def add_review(sku, email, stars, text=''):
    get_product(sku)
    if not 1 <= stars <= 5:
        raise ValueError('stars must be 1-5')
    REVIEWS.setdefault(sku, {})[email.strip().lower()] = {'stars': stars, 'text': text.strip()}


def average_rating(sku):
    reviews = REVIEWS.get(sku, {})
    if not reviews:
        return None
    return round(sum(r['stars'] for r in reviews.values()) / len(reviews), 1)


def top_rated(limit=3):
    rated = [(average_rating(sku), sku) for sku in REVIEWS if REVIEWS[sku]]
    return [sku for _rating, sku in sorted(rated, key=lambda pair: (-pair[0], pair[1]))[:limit]]
