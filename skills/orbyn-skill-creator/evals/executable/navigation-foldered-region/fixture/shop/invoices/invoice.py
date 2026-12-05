"""Printable invoices."""

from ..catalog import get_product
from ..money import format_money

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
