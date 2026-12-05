import unittest

import shop

START_STOCK = dict(shop.STOCK)


def reset():
    shop.CUSTOMERS.clear()
    shop.ORDERS.clear()
    shop.STOCK.clear()
    shop.STOCK.update(START_STOCK)


class ShopTests(unittest.TestCase):
    def setUp(self):
        reset()

    def test_money_round_trip(self):
        self.assertEqual(shop.to_cents('12.5'), 1250)
        self.assertEqual(shop.format_money(1205), '$12.05')

    def test_search_by_name_and_category(self):
        self.assertEqual(shop.search_products('clothing'), ['cap', 'tee'])
        self.assertEqual(shop.search_products('lamp'), ['lamp'])

    def test_cart_add_and_remove(self):
        cart = shop.Cart()
        cart.add('mug', 2)
        cart.remove('mug', 1)
        self.assertEqual(cart.lines(), [('mug', 1, 1200)])

    def test_single_item_with_percent_code(self):
        totals = shop.order_totals([('tee', 1, 2000)], 'save10')
        self.assertEqual((totals['discount'], totals['total']), (200, 1944))

    def test_single_item_with_amount_code(self):
        totals = shop.order_totals([('mug', 1, 1200)], 'FIVEOFF', region='export')
        self.assertEqual(totals['total'], 700)

    def test_gold_customers_get_loyalty_off(self):
        totals = shop.order_totals([('lamp', 1, 4500)], tier='gold', region='export')
        self.assertEqual(totals['loyalty'], 225)

    def test_free_domestic_shipping_over_threshold(self):
        self.assertEqual(shop.shipping_for('domestic', 2500, 8000), 0)
        self.assertEqual(shop.shipping_for('eu', 2500, 8000), 2100)

    def test_checkout_and_refund_restore_stock(self):
        customer = shop.register('Ann@Example.com', 'Ann')
        cart = shop.Cart()
        cart.add('lamp')
        order = shop.checkout(cart, customer)
        self.assertEqual(shop.STOCK['lamp'], 4)
        shop.refund(order['id'])
        self.assertEqual(shop.STOCK['lamp'], 5)
        self.assertEqual(shop.revenue(), 0)


if __name__ == '__main__':
    unittest.main()
