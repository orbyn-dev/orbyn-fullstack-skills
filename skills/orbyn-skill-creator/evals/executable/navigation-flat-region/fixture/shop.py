"""Shop backend: catalogue, customers, cart, pricing, shipping, orders and reports."""


# --- Money is kept in integer cents ---

def to_cents(amount):
    """Convert a decimal string such as '12.50' to cents."""
    whole, _, frac = str(amount).partition('.')
    frac = (frac + '00')[:2]
    sign = -1 if whole.startswith('-') else 1
    return sign * (abs(int(whole or '0')) * 100 + int(frac))


def format_money(cents):
    sign = '-' if cents < 0 else ''
    cents = abs(cents)
    return f'{sign}${cents // 100}.{cents % 100:02d}'


def percent_of(cents, percent):
    """Percent of an amount, rounded half up to the nearest cent."""
    return (cents * percent + 50) // 100


# --- Product catalogue ---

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


# --- Stock levels and reservations ---

STOCK = {'mug': 40, 'tee': 25, 'cap': 30, 'lamp': 5, 'book': 100}


def in_stock(sku, quantity=1):
    return STOCK.get(sku, 0) >= quantity


def reserve(sku, quantity):
    if not in_stock(sku, quantity):
        raise ValueError(f'not enough stock for {sku}')
    STOCK[sku] -= quantity


def release(sku, quantity):
    STOCK[sku] = STOCK.get(sku, 0) + quantity


# --- Product reviews and ratings ---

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


# --- Addresses and the sales region each country belongs to ---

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


# --- Customer accounts and loyalty tiers ---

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


# --- A shopping cart holds product codes and quantities ---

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


# --- Discount codes ---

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


# --- Sales tax by region ---

TAX_PERCENT = {'domestic': 8, 'eu': 20, 'export': 0}


def tax_for(region, taxable):
    if region not in TAX_PERCENT:
        raise ValueError(f'unknown region: {region}')
    return percent_of(taxable, TAX_PERCENT[region])


# --- Order totals: subtotal, discount, loyalty, tax ---

LOYALTY_PERCENT = {'standard': 0, 'silver': 2, 'gold': 5}


def line_total(quantity, unit_price):
    return quantity * unit_price


def order_totals(lines, code=None, tier='standard', region='domestic'):
    """Totals in cents for (sku, quantity, unit price) lines."""
    subtotal = 0
    discount = 0
    for _sku, quantity, unit_price in lines:
        subtotal += line_total(quantity, unit_price)
        if code:
            discount += discount_for(code, subtotal)
    discount = min(discount, subtotal)
    after_code = subtotal - discount
    loyalty = percent_of(after_code, LOYALTY_PERCENT[tier])
    taxable = after_code - loyalty
    tax = tax_for(region, taxable)
    return {'subtotal': subtotal, 'discount': discount, 'loyalty': loyalty, 'tax': tax,
            'total': taxable + tax}


# --- Shipping cost by weight and region ---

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


# --- Which carrier ships an order, and its delivery estimate ---

CARRIERS = {
    'domestic': [('PostLocal', 3000, 3), ('FreightCo', None, 5)],
    'eu': [('EuroParcel', 2000, 6), ('FreightCo', None, 9)],
    'export': [('WorldMail', 2000, 12), ('FreightCo', None, 15)],
}


def pick_carrier(region, weight_g):
    """First carrier whose weight limit fits, with its delivery days."""
    for name, max_weight, days in CARRIERS[region]:
        if max_weight is None or weight_g <= max_weight:
            return {'carrier': name, 'days': days}
    raise ValueError('no carrier for this parcel')


def tracking_code(order_id, carrier):
    return f'{carrier[:2].upper()}{order_id:06d}'


# --- Past orders and refunds ---

ORDERS = []


def orders_for(email):
    return [o for o in ORDERS if o['email'] == email.strip().lower()]


def find_order(order_id):
    for order in ORDERS:
        if order['id'] == order_id:
            return order
    raise KeyError(f'unknown order: {order_id}')


def refund(order_id):
    order = find_order(order_id)
    if order['status'] == 'refunded':
        raise ValueError('order already refunded')
    for sku, quantity, _price in order['lines']:
        release(sku, quantity)
    order['status'] = 'refunded'
    return order['grand_total']


# --- Turn a cart into an order ---

def checkout(cart, customer, code=None):
    if cart.is_empty():
        raise ValueError('cart is empty')
    lines = cart.lines()
    region = customer['region']
    totals = order_totals(lines, code, loyalty_tier(customer), region)
    shipping = shipping_for(region, cart.weight_g(), totals['total'])
    for sku, quantity, _price in lines:
        reserve(sku, quantity)
    order = {'id': len(ORDERS) + 1, 'email': customer['email'], 'lines': lines, 'code': normalise_code(code),
             'region': region, 'shipping': shipping, 'status': 'paid', **totals}
    order['grand_total'] = totals['total'] + shipping
    ORDERS.append(order)
    record_spend(customer, order['grand_total'])
    return order


# --- Return window rules ---

RETURN_DAYS = {'domestic': 30, 'eu': 14, 'export': 30}
FINAL_SALE = {'book'}


def can_return(order_id, sku, days_since_delivery, region):
    order = find_order(order_id)
    if order['status'] != 'paid':
        return False
    if sku in FINAL_SALE or sku not in {line[0] for line in order['lines']}:
        return False
    return days_since_delivery <= RETURN_DAYS[region]


# --- Printable invoices ---

TAX_LABEL = {'domestic': 'Sales tax', 'eu': 'VAT', 'export': 'Tax'}


def invoice_lines(order):
    rows = [f'{qty} x {get_product(sku)["name"]}  {format_money(qty * price)}' for sku, qty, price in order['lines']]
    if order['discount']:
        rows.append(f'Discount ({order["code"]})  -{format_money(order["discount"])}')
    if order['loyalty']:
        rows.append(f'Loyalty  -{format_money(order["loyalty"])}')
    rows.append(f'{TAX_LABEL[order["region"]]}  {format_money(order["tax"])}')
    rows.append(f'Shipping  {format_money(order["shipping"])}')
    rows.append(f'Total  {format_money(order["grand_total"])}')
    return rows


def render_invoice(order):
    return '\n'.join([f'Invoice #{order["id"]}', *invoice_lines(order)])


# --- Customer emails ---

SUBJECTS = {'confirmation': 'Your order #{id}', 'refund': 'Refund for order #{id}'}


def order_confirmation(order, customer):
    return {'to': customer['email'], 'subject': SUBJECTS['confirmation'].format(id=order['id']),
            'body': f'Hi {customer["name"]}, we received {format_money(order["grand_total"])}. Thank you!'}


def refund_notice(order, customer, amount):
    return {'to': customer['email'], 'subject': SUBJECTS['refund'].format(id=order['id']),
            'body': f'Hi {customer["name"]}, we refunded {format_money(amount)}.'}


# --- Bundle suggestions shown in the cart ---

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


# --- Sales reports ---

def revenue():
    return sum(o['grand_total'] for o in ORDERS if o['status'] == 'paid')


def units_by_product():
    units = {}
    for order in ORDERS:
        if order['status'] != 'paid':
            continue
        for sku, quantity, _price in order['lines']:
            units[sku] = units.get(sku, 0) + quantity
    return dict(sorted(units.items()))


def summary():
    paid = [o for o in ORDERS if o['status'] == 'paid']
    return f'{len(paid)} paid orders, revenue {format_money(revenue())}'
