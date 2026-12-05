"""Shipping cost by weight and region."""

BASE_RATE = {'domestic': 500, 'eu': 1500, 'export': 2500}
PER_KG = {'domestic': 100, 'eu': 300, 'export': 600}
FREE_OVER = {'domestic': 7500, 'eu': None, 'export': None}


def shipping_for(region, weight_g, goods_total):
    if region not in BASE_RATE:
        raise ValueError(f'unknown region: {region}')
    free_over = FREE_OVER[region]
    if free_over is not None and goods_total >= free_over:
        return 0
    kilos = (weight_g + 999) // 1000
    return BASE_RATE[region] + PER_KG[region] * max(kilos - 1, 0)
