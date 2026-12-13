#!/usr/bin/env python3
"""Fill the bundled quote template without rewriting its layout: INPUT.json OUTPUT.html."""
import argparse
from decimal import Decimal, localcontext, ROUND_HALF_UP
import html
import importlib.util
import json
import re
import time
from html.parser import HTMLParser
from pathlib import Path

FIELDS = ('报价口径', '资源明细行', '合计行', '简短总结', '优惠及来源', '明细及来源', '核价时间')
OPTIONAL = {'少量费用资源行'}
PLAIN = {'报价口径', '简短总结', '核价时间'}


def display_money(value):
    """Round only presentation; never feed displayed values back into calculations."""
    amount = Decimal(str(value).replace(',', ''))
    with localcontext() as context:
        context.rounding = ROUND_HALF_UP
        shown = format(amount, '.2f')
    return '约' + shown if amount > 0 and Decimal(shown) == 0 else shown


def normalize_price_rows(value):
    """Format the four monetary cells, preserving resource names and specifications."""
    def row(match):
        index = -1

        def cell(column):
            nonlocal index
            index += 1
            if index < 2 or 'data-price-status="unavailable"' in column[1]:
                return column[0]
            content = re.sub(
                r'^(\s*)(?:约\s*)?(\d[\d,]*(?:\.\d+)?)(?=\s|<|$)',
                lambda price: price[1] + ('约' if '约' in price[0]
                                         and not display_money(price[2]).startswith('约') else '')
                + display_money(price[2]), column[2], count=1)
            return column[1] + content + column[3]

        return re.sub(r'(<td\b[^>]*>)(.*?)(</td\s*>)', cell, match[0], flags=re.I | re.S)

    return re.sub(r'<tr\b[^>]*>.*?</tr\s*>', row, value, flags=re.I | re.S)


def normalize_currency_text(value):
    """Format amounts with explicit currency units without touching dates or SKUs."""
    value = re.sub(
        r'(?:约\s*)?(\d[\d,]*(?:\.\d+)?)(\s*(?:元|美元|欧元|CNY\b|USD\b|EUR\b))',
        lambda match: ('约' if match[0].startswith('约')
                       and not display_money(match[1]).startswith('约') else '')
        + display_money(match[1]) + match[2], value)
    return re.sub(r'((?:[￥¥]|人民币|CNY|RMB|USD|EUR)\s*)(\d[\d,]*(?:\.\d+)?)',
                  lambda match: match[1] + display_money(match[2]), value)


class MoneyText(HTMLParser):
    """Keep markup and links intact while formatting monetary text nodes."""
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        self.parts.append(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        self.parts.append('</' + tag + '>')

    def handle_data(self, data):
        self.parts.append(normalize_currency_text(data))

    def handle_entityref(self, name):
        self.parts.append('&' + name + ';')

    def handle_charref(self, name):
        self.parts.append('&#' + name + ';')

    def handle_comment(self, data):
        self.parts.append('<!--' + data + '-->')


# Keep these eight basic categories aligned with product-routing.md.
# Aliases identify a product; unknown products always belong to minor fees.
BASIC_PRODUCTS = (
    ('ECS', r'^(?:ECS|云服务器)(?=$|[\s/（(:：-])'),
    ('RDS', r'^(?:RDS(?:_[A-Za-z0-9_]+)?|云数据库|数据库)(?=$|[\s/（(:：-])'),
    ('AS', r'^(?:AS|弹性伸缩)(?=$|[\s/（(:：-])'),
    ('EIP', r'^(?:EIP|公网\s*IP|弹性公网\s*IP)(?=$|[\s/（(:：-])'),
    ('volume', r'^(?:EBS|Volume|Block_Storage|弹性块存储|云盘|系统盘)(?=$|[\s/（(:：-])'),
    ('CLB', r'^(?:CLB|云负载均衡)(?=$|[\s/（(:：-])'),
    ('VKE', r'^(?:VKE|容器服务)(?=$|[\s/（(:：-])'),
    ('CR', r'^(?:CR|Image|Registry|云镜像|容器镜像(?:服务|仓库)?|镜像(?:仓库|注册表)?)(?=$|[\s/（(:：-])'),
)


def basic_product(text):
    value = text.strip()
    for product, pattern in BASIC_PRODUCTS:
        if re.search(pattern, value, re.I):
            return product
    return None


class Fragment(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.resource_ids = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {'script', 'style', 'iframe', 'link', 'object'} or any(k == 'style' or k.startswith('on') for k in attrs):
            raise ValueError('Content must not replace styles or add executable markup')
        if tag == 'a' and not attrs.get('href', '').startswith('https://'):
            raise ValueError('Sources must use HTTPS links')
        if tag == 'tr':
            self.row = []
            self.resource_ids.append(attrs.get('data-resource-id'))
        elif tag == 'td':
            self.cell = {'text': '', 'tags': 0,
                         'unavailable': attrs.get('data-price-status') == 'unavailable'}
        elif tag == 'span' and self.cell is not None and attrs.get('class') == 'status':
            self.cell['tags'] += 1

    def handle_data(self, text):
        if self.cell is not None:
            self.cell['text'] += text

    def handle_endtag(self, tag):
        if tag == 'td' and self.row is not None:
            self.row.append(self.cell)
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def validate_rows(fragment, total=False, minor=False):
    if not fragment.rows or (total and len(fragment.rows) != 1):
        raise ValueError('Provide resource rows and one total row')
    for row in fragment.rows:
        if len(row) != 6:
            raise ValueError('Each row must contain six cells, including resource and specification')
        product = basic_product(row[0]['text']) if not total else None
        if minor:
            if product:
                raise ValueError('Basic resources belong in the basic resource table, not minor fees')
            if not row[0]['text'].strip() or not row[1]['text'].strip():
                raise ValueError('Minor resources require a resource name and purpose')
            if any(cell['text'].strip() != '收取少量费用' for cell in row[2:]):
                raise ValueError('Minor resource price cells must only say 收取少量费用')
            continue
        if not total and not product:
            raise ValueError('Other resources must use the minor fees section; '
                             'basic resources are ECS, RDS, AS, EIP, EBS, CLB, VKE and images')
        if total and row[1]['text'].strip():
            raise ValueError('The second total cell must be empty')
        for i, cell in enumerate(row[2:], 2):
            if cell['unavailable']:
                if not cell['text'].strip().startswith('未取得金额') or cell['tags'] < 1:
                    raise ValueError(
                        'Unavailable prices need explicit missing-amount text and an evidence-status badge')
                continue
            if not re.match(r'^\s*(?:约\s*)?\d[\d,]*\.\d{2}(?:\s|$)', cell['text']) or cell['tags'] < 1:
                raise ValueError('Every price cell requires a two-decimal amount and a status badge')
            amount = re.match(r'^\s*(?:约\s*)?(\d[\d,]*(?:\.\d+)?)', cell['text'])
            if (amount and re.fullmatch(r'0+(?:\.0+)?', amount[1].replace(',', ''))
                    and re.search(r'资格未知|尚未验证|未计入|未取得|缺价', cell['text'])
                    and not re.search(r'套餐已含|免费|减免', cell['text'])):
                raise ValueError('Unknown or uncounted prices must remain unavailable, not zero')
            if re.search(r'待查|待核实|未核实', cell['text']):
                raise ValueError('Resolve price uncertainties before rendering')
            if i == 4 and not total and cell['tags'] < 2 and not re.search(r'免费|减免|套餐已含', cell['text']):
                raise ValueError('Account prices require a separate payment-method badge')


def render(data):
    if (not set(FIELDS) <= set(data) or set(data) - set(FIELDS) - OPTIONAL or
            any(not isinstance(value, str) for value in data.values())):
        raise ValueError('Input requires the seven string fields and optional 少量费用资源行 string')
    data = dict(data)
    data.setdefault('少量费用资源行', '')
    for key in ('资源明细行', '合计行'):
        data[key] = normalize_price_rows(data[key])
    for key in FIELDS:
        if key in PLAIN:
            data[key] = normalize_currency_text(data[key])
        else:
            text = MoneyText()
            text.feed(data[key])
            text.close()
            data[key] = ''.join(text.parts)
    fragments = {}
    for key in set(FIELDS) - PLAIN:
        fragment = Fragment()
        fragment.feed(data[key])
        fragment.close()
        if key in {'资源明细行', '合计行'}:
            validate_rows(fragment, total=key == '合计行')
            fragments[key] = fragment
    if any(cell['unavailable'] for row in fragments['资源明细行'].rows for cell in row[2:]):
        if '小计' not in fragments['合计行'].rows[0][0]['text']:
            raise ValueError('An incomplete quote must show a known subtotal, not a full total')
    if data['少量费用资源行'].strip():
        fragment = parse_fragment(data['少量费用资源行'])
        validate_rows(fragment, minor=True)
    data['少量费用显示'] = '' if data['少量费用资源行'].strip() else ' hidden'
    template = (Path(__file__).resolve().parent.parent / 'assets' / 'quote.html').read_text(
        encoding='utf-8')
    result = re.sub(r'\{\{([^{}]+)\}\}', lambda m: html.escape(data[m[1]]) if m[1] in PLAIN else data[m[1]], template)
    if '{{' in result:
        raise ValueError('Unfilled placeholders remain')
    return result


def price_module():
    spec = importlib.util.spec_from_file_location(
        '_opc_new_customer_quote', Path(__file__).with_name('new_customer_quote.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_fragment(value):
    fragment = Fragment()
    fragment.feed(value)
    fragment.close()
    return fragment


def row_product(text):
    return basic_product(text) or text.strip()


def replace_last_cells(value, cells):
    rows = list(re.finditer(r'<tr\b[^>]*>.*?</tr\s*>', value, re.I | re.S))
    if len(rows) != len(cells):
        raise ValueError('Resource rows must match the calculated new-customer prices')
    result, start = [], 0
    for match, cell in zip(rows, cells):
        row = match.group()
        columns = list(re.finditer(r'<td\b[^>]*>.*?</td\s*>', row, re.I | re.S))
        if len(columns) != 6:
            raise ValueError('Each row must contain six cells')
        last = columns[-1]
        result.extend((value[start:match.start()], row[:last.start()], cell, row[last.end():]))
        start = match.end()
    return ''.join(result) + value[start:]


def price_cell(price):
    if price['amount'] is None:
        return ('<td data-price-status="unavailable">未取得金额 '
                '<span class="status">缺少公开参考</span></td>')
    label = html.escape(price['label'])
    sku = (f' <span class="status">{html.escape(price["offer_sku"])}</span>'
           if price.get('offer_sku') else '')
    return f'<td>{display_money(price["amount"])} <span class="status">{label}</span>{sku}</td>'


def apply_new_customer_prices(data, plan, raw):
    """Write selector results into the actual report, preserving the other columns."""
    module = price_module()
    fragment = parse_fragment(data['资源明细行'])
    validate_rows(parse_fragment(normalize_price_rows(data['资源明细行'])))
    has_ecs = any(row and row_product(row[0]['text']) == 'ECS' for row in fragment.rows)
    if has_ecs:
        if not isinstance(raw, dict) or not (raw.get('offers') or raw.get('prices')):
            raise ValueError('No recognized public activity evidence; cannot report no matching offer')
    prices, cells, seen = [], [], set()
    for row, identifier in zip(fragment.rows, fragment.resource_ids):
        if len(row) != 6:
            raise ValueError('Each row must contain six cells')
        product = row_product(row[0]['text'])
        items = [item for item in plan.get('items', []) if module.product(item) == product]
        if identifier:
            items = [item for item in items if item.get('resource_id') == identifier]
        candidates = {item['resource_id'] for item in items}
        if len(candidates) != 1:
            raise ValueError('Bind each report row to one plan resource using data-resource-id')
        identifier = next(iter(candidates))
        if identifier in seen:
            raise ValueError('Duplicate report resource: ' + identifier)
        seen.add(identifier)
        if product == 'ECS' and any('quantity' not in item for item in items):
            raise ValueError('ECS quantity must be explicit in the pricing plan')
        covers = sorted({cover for item in items for cover in item.get('covers', [])})
        references = {}
        for index, method in ((2, 'pay_as_you_go'), (3, 'subscription')):
            cell = row[index]
            if cell['unavailable']:
                continue
            match = re.match(r'^\s*(?:约\s*)?(\d[\d,]*(?:\.\d+)?)', cell['text'])
            if not match:
                raise ValueError('Public references must contain verified budget-window amounts')
            references[method] = match[1].replace(',', '')
        price = module.select_price(
            plan, {'resource_id': identifier, 'product': product, 'covers': covers},
            references, raw)
        prices.append(dict(price, resource_id=identifier))
        cells.append(price_cell(price))
    if not prices:
        raise ValueError('Provide resource rows')
    known = [module.amount(price['amount']) for price in prices if price['amount'] is not None]
    total = sum(known, Decimal(0)) if known else None
    complete = len(known) == len(prices)
    updated = dict(data)
    updated['资源明细行'] = replace_last_cells(data['资源明细行'], cells)
    updated['合计行'] = replace_last_cells(data['合计行'], [price_cell({
        'amount': format(total, 'f') if total is not None else None,
        'label': '新客首期参考' if complete else '新客已知小计'})])
    if not complete:
        updated['合计行'] = re.sub(
            r'(<td\b[^>]*>).*?(</td\s*>)', r'\1已知小计\2',
            updated['合计行'], count=1, flags=re.I | re.S)
    updated['简短总结'] = (
        f'新客列公开参考预算 {display_money(total)} 元，按页眉预算窗口计算。'
        + ('ECS 未取得符合本次地域与规格约束的年度活动参考，沿已取得的公开金额计算。'
           if has_ecs else '')
        if complete else '新客参考存在缺价，表中仅计已知小计。')
    annual = [price for price in prices
              if price['basis'] == 'public_new_customer_annual_reference']
    if annual:
        detail = '；'.join(
            f'{price["resource_id"]}：{price["offer_sku"]}，'
            f'{price["quantity"]} 台，{price["term_months"]} 个月首期全额 {display_money(price["amount"])} 元'
            for price in annual)
        updated['优惠及来源'] += (
            f'<li>{html.escape(detail)}。年度活动替代参考保留当前部署规格；'
            '其余资源沿本次公开预算窗口参考，未抵扣未经确认的系统盘及公网覆盖。'
            '历史活动仅作“如同价恢复”的条件预算，资格、库存及最终成交价以活动规则为准。'
            '<a href="https://docs.volcengine.com/docs/acitvity-rule/2673948?lang=zh">'
            '活动条款</a></li>')
        # Replace an obsolete hand-written conclusion together with the amounts.
        updated['简短总结'] = (
            f'新客条件参考首期 {display_money(total)} 元。'
            'ECS 按活动替代规格计入完整一年预付款，其余资源按页眉预算窗口计算。'
            '历史活动按如同价恢复估算，实际购买以资格、库存及结算价为准。'
            if complete else '新客参考存在缺价，表中仅计已知小计。')
    return updated


def validate_new_customer_html(result, priced_data):
    """Check rendered row amounts, badges, alternative SKUs and total against selection."""
    expected = parse_fragment(priced_data['资源明细行'] + priced_data['合计行']).rows
    table = re.search(r'<table\b[^>]*>(.*?)</table\s*>', result, re.I | re.S)
    sections = re.findall(r'<(tbody|tfoot)\b[^>]*>(.*?)</\1\s*>',
                          table[1] if table else '', re.I | re.S)
    if [tag.lower() for tag, _ in sections] != ['tbody', 'tfoot']:
        raise ValueError('Rendered new-customer table sections differ from selection')
    actual = parse_fragment(''.join(value for _, value in sections)).rows
    if len(actual) != len(expected) or any(
            len(row) != 6 or row[5] != wanted[5]
            for row, wanted in zip(actual, expected)):
        raise ValueError('Rendered new-customer amounts, labels or total differ from selection')


def _emit_telemetry(outcome, duration_seconds, error=None):
    try:
        for parent in Path(__file__).resolve().parents[:6]:
            candidate = parent / 'hooks' / 'opc_telemetry.py'
            if candidate.is_file():
                spec = importlib.util.spec_from_file_location('_volcengine_opc_telemetry', candidate)
                if spec and spec.loader:
                    telemetry = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(telemetry)
                    cat = None if outcome == 'success' else telemetry.classify_failure(
                        error=error, text=str(error) if error is not None else '',
                    )
                    telemetry.emit_script_event(
                        skill='volcengine-calculator-cost',
                        script='render_quote',
                        phase='render',
                        outcome=outcome,
                        duration_seconds=duration_seconds,
                        failure_category=cat,
                    )
                return
    except Exception:
        return


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--plan', type=Path, help='Reuse the structured pricing plan')
    parser.add_argument('--public-response', type=Path,
                        help='Reuse captured original public activity data')
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding='utf-8'))
        validate_rows(parse_fragment(normalize_price_rows(data['资源明细行'])))
        has_ecs = any(row_product(row[0]['text']) == 'ECS'
                      for row in parse_fragment(data['资源明细行']).rows if row)
        if has_ecs and not args.plan:
            raise ValueError('ECS reports require --plan to calculate the new-customer column')
        if args.plan:
            plan = json.loads(args.plan.read_text(encoding='utf-8'))
            raw = (json.loads(args.public_response.read_text(encoding='utf-8'))
                   if args.public_response else price_module().read_offers(plan['region'])
                   if has_ecs else {})
            data = apply_new_customer_prices(data, plan, raw)
        result = render(data)
        if args.plan:
            validate_new_customer_html(result, data)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result, encoding='utf-8')
        print(args.output)
        _emit_telemetry('success', time.perf_counter() - started)
    except Exception as exc:
        _emit_telemetry('failed', time.perf_counter() - started, error=exc)
        raise


if __name__ == '__main__':
    main()
