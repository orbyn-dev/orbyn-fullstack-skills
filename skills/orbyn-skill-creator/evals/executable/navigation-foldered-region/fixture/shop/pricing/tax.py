"""Sales tax by region."""

from ..money import percent_of

TAX_PERCENT = {'domestic': 8, 'eu': 20, 'export': 0}


def tax_for(region, taxable):
    if region not in TAX_PERCENT:
        raise ValueError(f'unknown region: {region}')
    return percent_of(taxable, TAX_PERCENT[region])
