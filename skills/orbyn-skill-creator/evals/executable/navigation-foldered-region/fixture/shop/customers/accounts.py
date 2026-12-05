"""Customer accounts and loyalty tiers."""

from .addresses import normalise_country, region_for_country

CUSTOMERS = {}


def register(email, name, country='US'):
    email = email.strip().lower()
    if '@' not in email:
        raise ValueError('invalid email')
    if email in CUSTOMERS:
        raise ValueError('email already registered')
    CUSTOMERS[email] = {'email': email, 'name': name, 'country': normalise_country(country),
                        'region': region_for_country(country), 'spent': 0}
    return CUSTOMERS[email]


def find_customer(email):
    return CUSTOMERS.get(email.strip().lower())


def loyalty_tier(customer):
    spent = customer['spent']
    if spent >= 50000:
        return 'gold'
    if spent >= 20000:
        return 'silver'
    return 'standard'


def record_spend(customer, cents):
    customer['spent'] += cents
