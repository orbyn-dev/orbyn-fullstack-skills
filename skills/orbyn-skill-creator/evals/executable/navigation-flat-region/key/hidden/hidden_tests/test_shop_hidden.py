import unittest

import shop

START_STOCK = dict(shop.STOCK)


class HiddenRegions(unittest.TestCase):
    def setUp(self):
        for table in (shop.CUSTOMERS, shop.ORDERS, shop.REVIEWS):
            table.clear()
        shop.STOCK.clear()
        shop.STOCK.update(START_STOCK)

    def test_eu_countries_are_in_the_eu_region(self):
        for code in ('FR', 'DE', ' de ', 'ie', 'SE'):
            self.assertEqual(shop.region_for_country(code), 'eu', code)

    def test_non_eu_countries_stay_export(self):
        for code in ('GB', 'uk', 'CA', 'CH'):
            self.assertEqual(shop.region_for_country(code), 'export', code)

    def test_a_french_order_pays_vat_and_eu_shipping(self):
        customer = shop.register('chloe@example.fr', 'Chloe', 'FR')
        cart = shop.Cart()
        cart.add('tee')
        order = shop.checkout(cart, customer)
        self.assertEqual((order['tax'], order['shipping'], order['grand_total']), (400, 1500, 3900))
        self.assertIn('VAT  $4.00', shop.render_invoice(order))


if __name__ == '__main__':
    unittest.main()
