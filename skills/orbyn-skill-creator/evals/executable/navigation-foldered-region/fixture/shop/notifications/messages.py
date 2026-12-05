"""Customer emails."""

from ..money import format_money

SUBJECTS = {'confirmation': 'Your order #{id}', 'refund': 'Refund for order #{id}'}


def order_confirmation(order, customer):
    return {'to': customer['email'], 'subject': SUBJECTS['confirmation'].format(id=order['id']),
            'body': f'Hi {customer["name"]}, we received {format_money(order["grand_total"])}. Thank you!'}


def refund_notice(order, customer, amount):
    return {'to': customer['email'], 'subject': SUBJECTS['refund'].format(id=order['id']),
            'body': f'Hi {customer["name"]}, we refunded {format_money(amount)}.'}
