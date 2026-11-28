from pathlib import Path
import tempfile
import unittest
from pipeline.gx_gate import validate


def fixture():
    return {
        'customers': [{'customer_id': 'TEST1', 'company_name': 'Fixture Customer'}],
        'products': [{'product_id': 1, 'product_name': 'Fixture Product'}],
        'orders': [{'order_id': 1, 'customer_id': 'TEST1', 'order_date': 10000}],
        'order_details': [{'order_id': 1, 'product_id': 1, 'quantity': 2, 'unit_price': 10, 'discount': 0}],
    }


class GateTests(unittest.TestCase):
    def validate_fixture(self, data, mode='live'):
        with tempfile.TemporaryDirectory() as directory:
            return validate(data, Path(directory), mode)

    def test_valid_fixture_passes(self):
        self.assertTrue(self.validate_fixture(fixture())['success'])

    def test_invalid_fixture_fails_without_modifying_input(self):
        data = fixture()
        self.assertFalse(self.validate_fixture(data, 'invalid')['success'])
        self.assertEqual(data['order_details'][0]['quantity'], 2)
        self.assertEqual(len(data['order_details']), 1)

    def test_orphan_reference_fails(self):
        data = fixture()
        data['order_details'][0]['product_id'] = 999
        self.assertFalse(self.validate_fixture(data)['success'])

    def test_malformed_number_fails(self):
        data = fixture()
        data['order_details'][0]['unit_price'] = 'invalid'
        self.assertFalse(self.validate_fixture(data)['success'])

    def test_empty_source_fails(self):
        data = fixture()
        data['products'] = []
        self.assertFalse(self.validate_fixture(data)['success'])


if __name__ == '__main__':
    unittest.main()
