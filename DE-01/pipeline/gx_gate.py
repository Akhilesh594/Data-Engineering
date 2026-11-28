"""Read-only GX gate. Execute with the isolated /opt/de01-gx interpreter."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sys

import pandas as pd
import psycopg2
from great_expectations.dataset import PandasDataset

FIELDS = {
    'customers': ['customer_id', 'company_name'],
    'products': ['product_id', 'product_name'],
    'orders': ['order_id', 'customer_id', 'order_date'],
    'order_details': ['order_id', 'product_id', 'quantity', 'unit_price', 'discount'],
}


def read_snapshot():
    rows = {name: [] for name in FIELDS}
    with closing(psycopg2.connect(os.environ['WAREHOUSE_DSN'], connect_timeout=15)) as conn:
        conn.set_session(isolation_level='REPEATABLE READ', readonly=True)
        with conn, conn.cursor() as cur:
            cur.execute('SELECT source_table, row_data FROM cdc_northwind.current_rows ORDER BY source_table, row_key')
            for table, row in cur.fetchall():
                if table in rows:
                    rows[table].append(row)
    return rows


def invalid_fixture(rows):
    """Copy and corrupt in memory only. Never write to source or warehouse."""
    fixture = {table: [dict(row) for row in records] for table, records in rows.items()}
    if not fixture['customers'] or not fixture['order_details']:
        raise ValueError('Invalid fixture requires a populated live snapshot')
    fixture['customers'][0]['customer_id'] = None
    fixture['order_details'].append(dict(fixture['order_details'][0]))
    fixture['order_details'][0]['quantity'] = -1
    fixture['order_details'][0]['discount'] = 1.5
    return fixture


def validate(rows, output_directory, fixture='live'):
    output_directory.mkdir(parents=True, exist_ok=True)
    if fixture not in {'live', 'invalid'}:
        raise ValueError('Fixture must be live or invalid')
    if fixture == 'invalid':
        rows = invalid_fixture(rows)
    datasets = {}
    for table, fields in FIELDS.items():
        frame = pd.DataFrame(rows[table]).reindex(columns=fields)
        for field in fields:
            if field.endswith('_id'):
                frame[field] = frame[field].map(lambda value: str(value) if pd.notna(value) else None)
        if table == 'order_details':
            for field in ['quantity', 'unit_price', 'discount']:
                frame[field] = pd.to_numeric(frame[field], errors='coerce')
            frame['quantity_is_integer'] = frame['quantity'].notna() & (frame['quantity'] % 1 == 0)
        if table == 'orders':
            frame['order_date'] = pd.to_numeric(frame['order_date'], errors='coerce')
        datasets[table] = PandasDataset(frame)

    results = []

    def check(table, expectation, **kwargs):
        result = getattr(datasets[table], expectation)(result_format='SUMMARY', catch_exceptions=True, **kwargs)
        encoded = result.to_json_dict()
        encoded['table'] = table
        results.append(encoded)
        print(f"GX {'PASS' if encoded['success'] else 'FAIL'}: {table}.{expectation}", flush=True)

    for table in FIELDS:
        check(table, 'expect_table_row_count_to_be_between', min_value=1)
    for table, key in [('customers', 'customer_id'), ('products', 'product_id'), ('orders', 'order_id')]:
        check(table, 'expect_column_values_to_not_be_null', column=key)
        check(table, 'expect_column_values_to_be_unique', column=key)
    for table, key in [('products', 'product_id'), ('orders', 'order_id'),
                       ('order_details', 'order_id'), ('order_details', 'product_id')]:
        check(table, 'expect_column_values_to_not_be_null', column=key)
        check(table, 'expect_column_values_to_match_regex', column=key, regex=r'^[1-9][0-9]*$')
    for table, field in [('customers', 'company_name'), ('products', 'product_name')]:
        check(table, 'expect_column_values_to_not_be_null', column=field)
        check(table, 'expect_column_values_to_match_regex', column=field, regex=r'\S')
    check('order_details', 'expect_compound_columns_to_be_unique', column_list=['order_id', 'product_id'])
    for field, minimum, maximum in [('quantity', 1, 32767), ('unit_price', 0, None), ('discount', 0, 1)]:
        check('order_details', 'expect_column_values_to_not_be_null', column=field)
        check('order_details', 'expect_column_values_to_be_between', column=field, min_value=minimum, max_value=maximum)
    check('order_details', 'expect_column_values_to_be_in_set', column='quantity_is_integer', value_set=[True])
    check('orders', 'expect_column_values_to_not_be_null', column='order_date')
    # Broad business date range, expressed as epoch-day values for the raw source.
    check('orders', 'expect_column_values_to_be_between', column='order_date', min_value=-25567, max_value=47482)
    for child, parent, field in [('orders', 'customers', 'customer_id'),
                                  ('order_details', 'orders', 'order_id'),
                                  ('order_details', 'products', 'product_id')]:
        valid = datasets[parent][field].dropna().tolist()
        check(child, 'expect_column_values_to_be_in_set', column=field, value_set=valid)
    for table, dataset in datasets.items():
        suite = dataset.get_expectation_suite(discard_failed_expectations=False).to_json_dict()
        (output_directory / f'{table}_suite.json').write_text(json.dumps(suite, indent=2), encoding='utf-8')
    failed = [r for r in results if not r['success']]
    report = {'success': not failed, 'fixture': fixture, 'expectation_count': len(results),
              'failed_count': len(failed), 'row_counts': {t: len(d) for t, d in datasets.items()},
              'results': results}
    (output_directory / 'gx_validation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f"GX summary: success={report['success']}, checks={len(results)}, failed={len(failed)}, fixture={fixture}", flush=True)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixture', choices=['live', 'invalid'], default='live')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    try:
        report = validate(read_snapshot(), args.output, args.fixture)
    except Exception as exc:
        (args.output / 'gx_error.json').write_text(json.dumps({'success': False, 'error': str(exc)}), encoding='utf-8')
        raise
    return 0 if report['success'] else 1


if __name__ == '__main__':
    sys.exit(main())
