"""Shop backend. Public functions are re-exported here; each folder owns one capability."""

from .money import to_cents, format_money, percent_of
from .catalog import PRODUCTS, STOCK, get_product, search_products, in_stock, reserve, release
from .customers import CUSTOMERS, register, find_customer, loyalty_tier, record_spend
from .cart import Cart
from .pricing import DISCOUNT_CODES, discount_for, normalise_code, tax_for, line_total, order_totals
from .shipping import shipping_for
from .orders import ORDERS, checkout, orders_for, find_order, refund
from .reports import revenue, units_by_product, summary
