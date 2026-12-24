#!/usr/bin/env python3
"""Read the official public catalog and prepare one campaign candidate; GET requests only."""
import argparse
import io
import json
import random
import re
import sys
import uuid
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, quote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from PIL import Image
from common import SITE, API, SKILL, PAGE_ID, PAGE_URL, SHEET_ID, SHEET_URL, digest, now, read, write, require, manifest
from publication_history import check_selection, load_history, product_id, scan_local, selection_plan

HOSTS = {'en.tsino-dynatron.com', 'enht.tsino-dynatron.com', 'www.tsino-dynatron.com', 'tsino-dynatron.com'}
MAX_ATTEMPTS = 10
MIN_HERO_EDGE = 300
HERO_EXTENSIONS = {'PNG': 'png', 'JPEG': 'jpg', 'WEBP': 'webp'}


class CandidateError(ValueError):
    pass


def safe_url(url):
    p = urlsplit(url)
    require(p.scheme in {'http', 'https'} and p.netloc in HOSTS, 'Unexpected source host or URL: ' + url)
    return urlunsplit(('https', p.netloc, quote(p.path, safe='/%:@-._~'), quote(p.query, safe='=&%+'), ''))


class Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, safe_url(newurl))


def get(url):
    req = Request(safe_url(url), headers={'User-Agent': 'QingnengProductPublisher/1.0 (public product research)'})
    with build_opener(Redirects()).open(req, timeout=30) as response:
        data = response.read(25 * 1024 * 1024 + 1)
        require(len(data) <= 25 * 1024 * 1024, 'Source response exceeds 25 MiB')
        return data


def get_json(url):
    data = json.loads(get(url))
    require(data.get('code') == 0, 'Public API returned an unexpected status')
    return data


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.images, self.skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.skip += 1
        if tag in {'p', 'div', 'li', 'br', 'tr', 'td', 'h3'}:
            self.parts.append(' ')
        if tag == 'img' and dict(attrs).get('src'):
            self.images.append(dict(attrs)['src'])

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.skip = max(0, self.skip - 1)
        self.parts.append(' ')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def plain(value):
    parser = Text()
    parser.feed(str(value or ''))
    text = re.sub(r'[\u200b-\u200f\ufeff]', '', ''.join(parser.parts))
    return re.sub(r'\s+', ' ', text).strip(), parser.images


def discover(fetch=get_json):
    by_id, pages, expected = {}, [], None
    for number in range(1, 101):
        url = API + '/api/product/list' + ('' if number == 1 else f'?pageNum={number}&pageSize=100')
        # If the first response is paginated, restart with a stable explicit page size.
        if number == 1:
            data = fetch(url)
            if len(data.get('rows', [])) < int(data.get('total', 0)):
                url = API + '/api/product/list?pageNum=1&pageSize=100'
                data = fetch(url)
        else:
            data = fetch(url)
        rows = data.get('rows')
        require(isinstance(rows, list) and type(data.get('total')) is int, 'Catalog schema changed')
        if expected is None:
            expected = data['total']
        require(expected == data['total'], 'Catalog changed during pagination; restart later')
        before = len(by_id)
        for row in rows:
            require(isinstance(row, dict) and str(row.get('productId', '')).isdigit(), 'Invalid catalog product')
            pid = str(row['productId'])
            if pid in by_id:
                require(by_id[pid] == row, 'Conflicting duplicate catalog product')
            by_id[pid] = row
        pages.append({'url': url, 'rows': len(rows), 'new_ids': len(by_id) - before})
        require(len(by_id) <= expected, 'Catalog total smaller than unique product count')
        if len(by_id) == expected:
            break
        require(len(by_id) > before, 'Catalog pagination repeated or ended before total')
    require(len(by_id) == expected and expected > 0, 'Incomplete or empty catalog')
    for item in by_id.values():
        require(str(item.get('status')) in {'0', '1'}, 'Unrecognized product status')
    active = [row for row in by_id.values() if str(row['status']) == '0']
    return {'fetched_at': now(), 'complete': True, 'total': expected, 'unique_count': len(by_id),
            'active_count': len(active), 'pages': pages, 'products': active}


def extract(raw, categories):
    if not plain(raw.get('productName'))[0]:
        raise CandidateError('Missing product title')
    if str(raw.get('status')) != '0':
        raise CandidateError('Product is inactive')
    fields, images = {}, []
    for key in ['productName', 'subhead', 'description', 'featuresAndBenefits', 'specifications']:
        fields[key], found = plain(raw.get(key))
        images.extend(found)
    by_id = {row['categoryId']: row for row in categories}
    current, ancestry, seen = raw.get('categoryId'), [], set()
    while current and current in by_id and current not in seen:
        seen.add(current)
        ancestry.insert(0, by_id[current]['categoryName'])
        current = by_id[current].get('parentId')
    fields['category'] = ' > '.join(ancestry)
    if len((fields['description'] + ' ' + fields['featuresAndBenefits']).split()) < 35:
        raise CandidateError('Insufficient product-specific descriptive text')
    if not raw.get('coverImage'):
        raise CandidateError('Missing hero image')
    return {'product_id': str(raw['productId']), 'title': fields['productName'],
            'url': SITE + '/cp_xqy?pId=' + str(raw['productId']), 'source_fields': fields,
            'image_only_specifications': bool(images) and not fields['specifications'],
            'reference_images': images, 'hero_url': safe_url(raw['coverImage']),
            'source_api_url': API + '/api/product/info?productId=' + str(raw['productId']),
            'fetched_at': now(), 'review_required': True}


def read_hero(url, *, decode=False):
    data = get(url)
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            size, fmt = img.size, img.format
            if decode and fmt in HERO_EXTENSIONS and min(size) >= MIN_HERO_EDGE:
                img.load()  # JPEG verification alone can miss truncated slides.
    except (OSError, ValueError, SyntaxError) as exc:
        raise CandidateError('Unusable hero image') from exc
    if fmt not in HERO_EXTENSIONS:
        raise CandidateError('Hero resolution/format unsuitable')
    return data, size, fmt


def select_hero(product, raw):
    """Keep the cover unless its native short edge is too small."""
    cover = product['hero_url']
    data, size, fmt = read_hero(cover)
    if min(size) >= MIN_HERO_EDGE:
        return data, size, fmt

    gallery = raw.get('detailImages')
    require(gallery is None or isinstance(gallery, str), 'Unexpected detailImages schema')
    seen = {cover}
    for index, entry in enumerate((gallery or '').split(',')):
        entry = entry.strip()
        if not entry:
            continue
        try:
            url = safe_url(entry)
        except ValueError:
            continue  # Never fetch an invalid or off-site slide.
        if url in seen:
            continue
        seen.add(url)
        try:
            slide, dimensions, slide_format = read_hero(url, decode=True)
        except CandidateError:
            continue
        if min(dimensions) >= MIN_HERO_EDGE:
            product.update(cover_url=cover, cover_dimensions=list(size),
                           hero_source=f'detailImages[{index}]', hero_url=url)
            return slide, dimensions, slide_format
    raise CandidateError(f'Cover {size[0]}x{size[1]} below {MIN_HERO_EDGE}px short edge '
                         'and no suitable detailImages slide')


def ensure_reselectable(job):
    for path in job.glob('candidates/*/manifest.json'):
        data = manifest(path)
        require(not data.get('submission_history') and data['channels']['facebook']['status'] != 'published', 'Reselection forbidden after any submission marker')


def run(args):
    if args.retry_from:
        require(not args.product_url and bool(args.reason), 'Retry needs reason and cannot change target URL')
        old_path = args.retry_from.resolve()
        old = manifest(old_path)
        job = old_path.parent.parent.parent
        ledger = read(job / 'selection-ledger.json')
        require(not ledger['targeted'], 'Explicitly targeted product cannot be substituted')
        ensure_reselectable(job)
        require(ledger['attempts'][-1].get('manifest') == str(old_path.relative_to(job)), 'Only the current candidate can be rejected')
        require(ledger['attempts'][-1]['status'] == 'selected', 'Candidate already rejected')
        mode = old['mode']
        history_path = getattr(args, 'history', None) or job / 'publication-history.json'
        history = load_history(history_path, job.parent) if mode == 'live' else read(history_path)
        entries = history['entries'] + scan_local(job.parent)
        catalog, plan = check_selection(job, old, entries)
        ledger['attempts'][-1].update(status='rejected', reason=args.reason)
        old['selection_status'] = 'rejected'
        write(old_path, old)
        write(job / 'publication-history.json', history)
        ledger['pool'] = [pid for pid in ledger['pool'] if pid in plan['pool']]
        ledger['history_skipped'] = plan['history_skipped']
        ledger.update(cycle=plan['cycle'], catalog_sha256=digest(job / 'catalog.json'))
        write(job / 'selection-ledger.json', ledger)
    else:
        args.output_root.mkdir(parents=True, exist_ok=True)
        history_path = getattr(args, 'history', None)
        require(args.mode != 'live' or history_path is not None, 'Live selection requires --history after reading publication records')
        history = load_history(history_path, args.output_root) if history_path else {
            'complete': False, 'dry_run_local_only': True, 'checked_at': now(),
            'runs_root': str(args.output_root.resolve()), 'entries': scan_local(args.output_root)}
        entries = history['entries'] + scan_local(args.output_root)
        common_js = get(SITE + '/js/common.js').decode()
        require(re.search(r'API_BASE_URL\s*=\s*[\"\']' + re.escape(API) + r'[\"\']', common_js), 'Official backend declaration changed')
        catalog = discover()
        job = (args.output_root / (now().replace(':', '').replace('+', '-') + '-' + uuid.uuid4().hex[:6])).resolve()
        job.mkdir(parents=True)
        write(job / 'catalog.json', catalog)
        write(job / 'publication-history.json', history)
        (job / 'site-common.js').write_text(common_js)
        selected = product_id(args.product_url) if args.product_url else None
        plan = selection_plan(catalog, entries, selected)
        if not selected:
            random.SystemRandom().shuffle(plan['pool'])
        ledger = {**plan, 'created_at': now(), 'targeted': bool(selected), 'max_candidates': MAX_ATTEMPTS,
                  'history_checked_at': history['checked_at'], 'catalog_sha256': digest(job / 'catalog.json'),
                  'eligible_count': len(plan['pool']), 'attempts': []}
        write(job / 'selection-ledger.json', ledger)
        mode = args.mode
    categories = get_json(API + '/api/product/category/list')['data']
    require(isinstance(categories, list), 'Category schema changed')
    write(job / 'categories.json', categories)
    tried = {a['product_id'] for a in ledger['attempts']}
    remaining = [pid for pid in ledger['pool'] if pid not in tried]
    for pid in remaining:
        if len(ledger['attempts']) >= MAX_ATTEMPTS:
            break
        folder = job / 'candidates' / f'{len(ledger["attempts"]) + 1:02d}-{pid}'
        (folder / 'source').mkdir(parents=True)
        (folder / 'evidence').mkdir()
        attempt = {'product_id': pid, 'url': SITE + '/cp_xqy?pId=' + pid, 'status': 'reviewing', 'at': now()}
        ledger['attempts'].append(attempt)
        write(job / 'selection-ledger.json', ledger)
        try:
            raw = get_json(API + '/api/product/info?productId=' + pid)['data']
            require(isinstance(raw, dict) and str(raw.get('productId')) == pid, 'Detail identity/schema mismatch')
            write(folder / 'source/product-raw.json', raw)
            product = extract(raw, categories)
            hero, size, fmt = select_hero(product, raw)
            hero_name = 'source/hero.' + HERO_EXTENSIONS[fmt]
            (folder / hero_name).write_bytes(hero)
            product['hero_path'], product['hero_dimensions'] = hero_name, list(size)
            write(folder / 'product.json', product)
            write(folder / 'publication-history.json', history)
            (folder / 'source/product.txt').write_text('\n\n'.join(k + '\n' + v for k, v in product['source_fields'].items()), encoding='utf-8')
            path = folder / 'manifest.json'
            data = {'schema_version': 1, 'skill': SKILL, 'created_at': now(), 'mode': mode,
                    'history_policy': 1, 'cycle': ledger['cycle'], 'copy_link_policy': 'no-websites',
                    'target': {'website': SITE, 'facebook_page_id': PAGE_ID, 'facebook_page_url': PAGE_URL},
                    'product': {'id': pid, 'title': product['title'], 'url': product['url']},
                    'selection_status': 'selected', 'selection_ledger': '../../selection-ledger.json',
                    'disabled_channels': ['website', 'linkedin'],
                    'channels': {'facebook': {'status': 'pending'}}, 'submission_history': [],
                    'reporting': {'google_sheet': {'status': 'pending', 'spreadsheet_id': SHEET_ID, 'url': SHEET_URL}},
                    'artifacts': {'product': 'product.json', 'keywords': 'keyword-plan.json', 'copy': 'facebook.txt',
                                  'review': 'review.json', 'social': 'social.webp', 'transport': 'social-upload.jpg'}}
            write(path, data)
            attempt.update(status='selected', manifest=str(path.relative_to(job)))
            write(job / 'selection-ledger.json', ledger)
            return {'status': 'source_ready', 'manifest': str(path), 'candidate_count': len(ledger['attempts']),
                    'catalog_count': catalog['unique_count'], 'eligible_count': ledger['eligible_count'],
                    'cycle': ledger['cycle'], 'rollover': ledger.get('rollover', False),
                    'history_skipped': ledger['history_skipped'], 'title': product['title']}
        except CandidateError as exc:
            attempt.update(status='rejected', reason=str(exc))
            write(job / 'selection-ledger.json', ledger)
        except Exception as exc:
            attempt.update(status='blocked', reason=str(exc))
            write(job / 'selection-ledger.json', ledger)
            raise
    raise ValueError('Candidate budget or pool exhausted; inspect ' + str(job / 'selection-ledger.json'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['live', 'dry-run'], default='dry-run')
    parser.add_argument('--product-url')
    parser.add_argument('--output-root', type=Path, default=Path.cwd() / 'campaign-runs')
    parser.add_argument('--retry-from', type=Path)
    parser.add_argument('--reason')
    parser.add_argument('--history', type=Path, help='Fresh reconciled publication-history JSON (required for live selection)')
    args = parser.parse_args()
    skill_dir = Path(__file__).resolve().parents[1]
    require(not args.output_root.resolve().is_relative_to(skill_dir), 'Campaign output must be outside the skill directory; pass --output-root')
    print(json.dumps(run(args), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('error: ' + str(exc), file=sys.stderr)
        raise SystemExit(1)
