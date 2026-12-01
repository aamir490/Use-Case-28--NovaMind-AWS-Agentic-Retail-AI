"""Export only curated, synthetic read-only UI fields. No AWS operations."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main():
    data = ROOT / '_audit/data/retail-demo'
    manifest = json.loads((data / 'manifest.json').read_text(encoding='utf-8'))
    raw = (data / 'items.jsonl').read_bytes()
    if manifest.get('schema') != 'novamind-demo-v1' or hashlib.sha256(raw).hexdigest() != manifest['sha256']:
        raise SystemExit('STOP: synthetic dataset integrity check failed')
    if set(manifest['shops']) != {'demo-nashik', 'demo-pune', 'demo-mumbai'}:
        raise SystemExit('STOP: unexpected demo shop set')
    rows = [json.loads(line) for line in raw.splitlines()]
    if len(rows) != manifest['items']:
        raise SystemExit('STOP: item count mismatch')
    result = {'end_date': manifest['end_date'], 'shops': {}}
    for shop in manifest['shops']:
        partition = [r for r in rows if r['pk'] == 'SHOP#' + shop]
        catalog = {r['sku']: r for r in partition if r['sk'].startswith('SKU#')}
        if len(catalog) != 100 or any(r.get('source') != 'synthetic_demo' for r in catalog.values()):
            raise SystemExit('STOP: unexpected catalog')
        items = []
        for r in partition:
            if r['sk'].startswith('INV#'):
                sku = r['sk'][4:]
                p = catalog[sku]
                items.append({'sku': sku, 'quantity': str(r['quantity']), 'name': p['name'], 'category': p['category'], 'reorder_level': str(p['reorder_level'])})
        days = [{'date': r['sk'][8:], 'sold_quantity': str(r.get('sold_quantity', 0)), 'sales_paise': str(r.get('sales_paise', 0))} for r in partition if r['sk'].startswith('AGG#DAY#') and len(r['sk']) == 18]
        if sum(int(d['sales_paise']) for d in days) != manifest['shops'][shop]['sales_paise']:
            raise SystemExit('STOP: sales reconciliation failed')
        result['shops'][shop] = {'items': items, 'days': sorted(days, key=lambda d: d['date'])}
    output = ROOT / 'frontend/public/demo-data.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('Exported verified synthetic dashboard data:', output)

if __name__ == '__main__':
    main()
