import unittest

import shop

START_STOCK = dict(shop.STOCK)


class HiddenDiscounts(unittest.TestCase):
    def setUp(self):
        shop.CUSTOMERS.clear()
        shop.ORDERS.clear()
        shop.STOCK.clear()
        shop.STOCK.update(START_STOCK)

    def test_percent_code_applies_once_to_the_whole_order(self):
        lines = [('mug', 1, 1200), ('tee', 1, 2000)]
        self.assertEqual(shop.order_totals(lines, 'SAVE10', region='export')['discount'], 320)

    def test_amount_code_applies_once_per_order(self):
        lines = [('book', 2, 800), ('cap', 1, 1500), ('mug', 1, 1200)]
        self.assertEqual(shop.order_totals(lines, 'FIVEOFF', region='export')['discount'], 500)

    def test_minimum_spend_code_uses_the_order_subtotal(self):
        lines = [('lamp', 2, 4500), ('tee', 1, 2000)]
        self.assertEqual(shop.order_totals(lines, 'BIG15', region='export')['discount'], 1650)

    def test_checkout_total_with_several_products(self):
        customer = shop.register('bo@example.com', 'Bo', region='export')
        cart = shop.Cart()
        cart.add('mug')
        cart.add('tee')
        order = shop.checkout(cart, customer, 'SAVE10')
        self.assertEqual((order['discount'], order['total'], order['grand_total']), (320, 2880, 5380))


if __name__ == '__main__':
    unittest.main()
