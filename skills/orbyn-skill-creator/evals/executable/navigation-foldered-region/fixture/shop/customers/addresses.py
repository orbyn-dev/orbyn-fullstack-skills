"""Addresses and the sales region each country belongs to."""

DOMESTIC = 'US'
EU_COUNTRIES = set('AT BE DE DK ES FI FR IE IT NL PL PT SE'.split(','))
ALIASES = {'UK': 'GB', 'USA': 'US', 'UNITED STATES': 'US'}


def normalise_country(code):
    code = (code or '').strip().upper()
    if not code:
        raise ValueError('country is required')
    return ALIASES.get(code, code)


def region_for_country(code):
    """Sales region for tax and shipping: domestic, eu or export."""
    code = normalise_country(code)
    if code == DOMESTIC:
        return 'domestic'
    if code in EU_COUNTRIES:
        return 'eu'
    return 'export'


def format_address(street, city, postcode, country):
    country = normalise_country(country)
    lines = [street.strip(), f'{postcode.strip()} {city.strip()}'.strip(), country]
    return '\n'.join(line for line in lines if line)
