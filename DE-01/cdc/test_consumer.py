import json
import unittest
from consumer import decode_event


def encoded(value):
    return json.dumps(value).encode()


class EventContractTests(unittest.TestCase):
    def event(self, op, after=None, table='customers'):
        return encoded({'op': op, 'after': after, 'source':
            {'db': 'northwind', 'schema': 'public', 'table': table}})

    def test_insert_and_update_use_after(self):
        for op in ('r', 'c', 'u'):
            row = {'customer_id': 'ZCDC1', 'company_name': 'CDC Test'}
            result = decode_event('northwind_cdc.public.customers', encoded({'customer_id': 'ZCDC1'}), self.event(op, row))
            self.assertEqual(result[3], row)

    def test_delete_uses_key_even_without_before_image(self):
        result = decode_event('northwind_cdc.public.customers', encoded({'customer_id': 'ZCDC1'}), self.event('d'))
        self.assertEqual(result[2], 'd')
        self.assertEqual(result[1], {'customer_id': 'ZCDC1'})

    def test_tombstone_does_not_reinsert(self):
        result = decode_event('northwind_cdc.public.customers', encoded({'customer_id': 'ZCDC1'}), None)
        self.assertEqual(result[2], 'tombstone')
        self.assertIsNone(result[3])

    def test_composite_key_required(self):
        with self.assertRaises(ValueError):
            decode_event('northwind_cdc.public.order_details', encoded({'order_id': 10248}), self.event('d', table='order_details'))

    def test_inconsistent_key_and_truncate_rejected(self):
        with self.assertRaises(ValueError):
            decode_event('northwind_cdc.public.customers', encoded({'customer_id': 'ZCDC1'}), self.event('u', {'customer_id': 'OTHER'}))
        with self.assertRaises(ValueError):
            decode_event('northwind_cdc.public.customers', encoded({'customer_id': 'ZCDC1'}), self.event('t'))


if __name__ == '__main__':
    unittest.main()
