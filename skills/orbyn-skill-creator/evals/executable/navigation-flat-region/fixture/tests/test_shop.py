import unittest

import shop

START_STOCK = dict(shop.STOCK)


def reset():
    for table in (shop.CUSTOMERS, shop.ORDERS, shop.REVIEWS):
        table.clear()
    shop.STOCK.clear()
    shop.STOCK.update(START_STOCK)


class ShopTests(unittest.TestCase):
    def setUp(self):
        reset()

    def test_money_round_trip(self):
        self.assertEqual(shop.to_cents('12.5'), 1250)
        self.assertEqual(shop.format_money(1205), '$12.05')

    def test_country_codes_are_normalised(self):
        self.assertEqual(shop.normalise_country(' usa '), 'US')
        self.assertEqual(shop.normalise_country('uk'), 'GB')

    def test_domestic_and_export_regions(self):
        self.assertEqual(shop.region_for_country('US'), 'domestic')
        self.assertEqual(shop.region_for_country('CA'), 'export')

    def test_tax_and_shipping_by_region(self):
        self.assertEqual(shop.tax_for('eu', 1000), 200)
        self.assertEqual(shop.shipping_for('eu', 900, 3000), 1500)

    def test_domestic_checkout_and_invoice(self):
        customer = shop.register('ann@example.com', 'Ann')
        cart = shop.Cart()
        cart.add('tee')
        order = shop.checkout(cart, customer)
        self.assertEqual((order['tax'], order['shipping'], order['grand_total']), (160, 500, 2660))
        self.assertIn('Sales tax  $1.60', shop.render_invoice(order))

    def test_reviews_and_bundles(self):
        shop.add_review('mug', 'a@x.io', 5)
        shop.add_review('mug', 'b@x.io', 4)
        self.assertEqual(shop.average_rating('mug'), 4.5)
        self.assertEqual(shop.matching_bundles(['lamp', 'book', 'mug']), ['Desk set'])

    def test_returns_and_refund(self):
        customer = shop.register('bo@example.com', 'Bo', 'CA')
        cart = shop.Cart()
        cart.add('lamp')
        order = shop.checkout(cart, customer)
        self.assertTrue(shop.can_return(order['id'], 'lamp', 20, customer['region']))
        shop.refund(order['id'])
        self.assertEqual(shop.STOCK['lamp'], 5)


if __name__ == '__main__':
    unittest.main()
