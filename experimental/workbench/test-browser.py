"""Optional end-to-end checks. Run with Python Playwright and Chromium."""
import csv
import io
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent
SITE = 'http://127.0.0.1:8767/'
CONFIG = json.loads((ROOT.parents[1] / 'vercel.json').read_text())
POLICY = next(dict((h['key'], h['value']) for h in rule['headers'])
              for rule in CONFIG['headers'] if rule['source'] == '/workbench-preview.html')
HTML = ROOT.parents[1] / 'vercel-demo/public/workbench-preview.html'


def exercise(browser, width):
    touch = width < 820
    page = browser.new_page(viewport={'width': width, 'height': 844},
                            has_touch=touch, is_mobile=touch)
    page.set_default_timeout(4500)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))

    def serve(route):
        url = route.request.url
        if url == SITE + 'workbench-preview.html' and route.request.is_navigation_request():
            route.fulfill(path=HTML, headers=POLICY, content_type='text/html')
        else:
            errors.append(url)
            route.abort()

    page.route('**/*', serve)
    page.goto(SITE + 'workbench-preview.html')
    loc = page.locator

    def click(selector):
        node = loc(selector)
        node.tap() if touch else node.click()

    def download(selector):
        with page.expect_download() as saved:
            click(selector)
        return saved.value.path().read_bytes()

    def select(role, content=None, prefix=''):
        name = role + '.csv'
        data = content or (ROOT / 'fixtures' / name).read_bytes()
        loc('#' + role + '-file').set_input_files(
            dict(name=prefix + name, mimeType='text/csv', buffer=data))

    def load(data):
        with page.expect_file_chooser() as chooser:
            click('#recipe-load')
        chooser.value.set_files(dict(name='setup.json', mimeType='application/json', buffer=data))

    def evidence():
        click('#run')
        expect(loc('#status-footer')).to_contain_text('FAIL')
        click('[data-tab=evidence]')
        expect(loc('#evidence-rows tr')).to_have_count(3)
        rows = list(csv.DictReader(io.StringIO(download('#download-evidence').decode('utf-8-sig'))))
        assert sum(int(row['difference_paise']) for row in rows) == 1
        return [{k: v for k, v in row.items() if not k.endswith('_file')} for row in rows]

    def shot(label):
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        if os.getenv('SCREENSHOTS'):
            page.screenshot(path=Path(os.environ['SCREENSHOTS']) / f'{label}-{width}.png')

    click('.intro-actions button[data-page=workspace]')
    select('original')
    select('report')
    expect(loc('#mapping')).to_be_visible()
    expect(loc('#confirm-map')).to_be_disabled()
    expect(loc('#run')).to_be_enabled()
    expect(loc('#mapping-summary')).to_contain_text('order_id')
    expect(loc('#column-editor')).not_to_have_attribute('open','')
    expect(loc('#shared-basis')).to_have_attribute('aria-invalid','true')
    expect(loc('#basis-status')).to_contain_text('Required: choose what the amounts')
    expect(loc('#shared-basis')).to_have_css('border-top-width','2px')
    click('#run')
    expect(loc('#error')).to_contain_text('Required: choose what the amounts')
    expect(loc('#shared-basis')).to_be_focused()
    expect(loc('#results')).to_be_hidden()
    loc('#shared-basis').select_option('unknown')
    expect(loc('#shared-basis')).to_have_attribute('aria-invalid','true')
    expect(loc('#basis-status')).to_contain_text('Different or uncertain')
    click('#run')
    expect(loc('#error')).to_contain_text('Different or uncertain')
    expect(loc('#results')).to_be_hidden()
    loc('#shared-basis').select_option('gross')
    expect(loc('#shared-basis')).to_have_attribute('aria-invalid','false')
    expect(loc('#basis-status')).to_contain_text('Both files use')
    expect(loc('#run')).to_be_enabled()
    click('#run')
    expect(loc('#confirm-map')).to_have_attribute('aria-invalid','true')
    expect(loc('#results')).to_be_hidden()
    click('#confirm-map')
    recipe = download('#recipe-save')
    assert b'00101' not in recipe and b'.csv' not in recipe and b'confirm' not in recipe
    baseline = evidence()
    click('#edit-files')
    load(b'{broken')
    expect(loc('#error')).to_contain_text('Recipe not loaded')
    expect(loc('#return-results')).to_be_hidden()
    expect(loc('#confirm-map')).not_to_be_checked()
    page.reload()
    expect(loc('#mapping')).to_be_hidden()
    select('original', prefix='new-')
    select('report', prefix='new-')
    load(recipe)
    expect(loc('#recipe-status')).to_contain_text('Recipe loaded')
    expect(loc('#run')).to_be_enabled()
    click('#map-undo')
    expect(loc('#shared-basis')).to_have_value('')
    click('#map-redo')
    expect(loc('#shared-basis')).to_have_value('gross')
    expect(loc('#confirm-map')).not_to_be_checked()
    loc('#mapping').evaluate("el=>el.scrollIntoView({block:'start'})")
    expect(loc('#basis-status')).to_contain_text('Gross total (including tax)')
    shot('mapping')
    click('#confirm-map')
    assert baseline == evidence()
    shot('evidence')
    click('[data-tab=sql]')
    loc('#query').fill('DELETE FROM source')
    click('#run-query')
    expect(loc('#query-status')).to_contain_text('SELECT')
    click('#edit-files')
    click('#confirm-map')
    expect(loc('#return-results')).to_be_hidden()
    expect(loc('#run')).to_be_enabled()
    click('#confirm-map')
    click('#run')
    click('#edit-files')
    loc('#shared-basis').select_option('net')
    expect(loc('#return-results')).to_be_hidden()
    expect(loc('#confirm-map')).not_to_be_checked()
    load(b' ' * 65537)
    expect(loc('#error')).to_contain_text('64 KB')
    for header, data in [('date,reference,amount', '2026-12-08,00101,500'),
                         ('reference,date,amount,new', '00101,2026-12-08,500,X'),
                         ('reference,date,price', '00101,2026-12-08,500')]:
        select('report', (header + '\n' + data).encode())
        load(recipe)
        expect(loc('#error')).to_contain_text('Report headers changed')
        expect(loc('#report-id')).to_have_value('')
        expect(loc('#run')).to_be_enabled()
    for role, fields in [('original', ['order_id', 'order_date', 'order_total_inr']),
                         ('report', ['reference', 'date', 'price'])]:
        for field, value in zip(['id', 'date', 'amount'], fields):
            loc('#' + role + '-' + field).select_option(value)
    loc('#shared-basis').select_option('gross')
    click('#confirm-map')
    click('#run')
    click('#edit-files')
    select('report', b'reference,date,amount\n00101,2026-12-08,1.001')
    expect(loc('#mapping')).to_be_visible()
    expect(loc('#return-results')).to_be_hidden()
    expect(loc('#confirm-map')).not_to_be_checked()
    load(recipe)
    expect(loc('#recipe-status')).to_contain_text('Recipe loaded')
    click('#confirm-map')
    click('#run')
    expect(loc('#error')).to_contain_text('unsupported INR')
    expect(loc('#results')).to_be_hidden()
    click('#use-invoice-example')
    expect(loc('#original-scope')).to_have_value('supplier_id')
    loc('#column-editor').evaluate('e=>e.open=true')
    loc('#report-scope').select_option('')
    expect(loc('#confirm-map')).to_be_disabled()
    expect(loc('#run')).to_be_enabled()
    click('#map-undo')
    click('#confirm-map')
    click('#run')
    expect(loc('#evidence-rows tr')).to_have_count(4)
    click('#finding-categories button[data-filter="kind:Amount changed"]')
    expect(loc('#result-rows tr')).to_have_count(1)
    expect(loc('#result-rows')).to_contain_text('Amount changed')
    click('#result-rows tr')
    if touch:
        expect(loc('#record-detail')).to_be_focused()
        assert loc('#record-detail').is_in_viewport() if hasattr(loc('#record-detail'),'is_in_viewport') else loc('#record-detail').bounding_box()['y'] < 844
        click('#record-detail button')
        expect(loc('#result-rows tr')).to_be_focused()
    click('#restart')
    select('original', b'order_id,order_date,order_total_inr\n001,2026-12-08,99.99')
    select('report', b'reference,date,amount\n001,2026-12-09,99.99')
    expect(loc('#mapping')).to_be_visible()
    loc('#shared-basis').select_option('gross');click('#confirm-map');click('#run')
    expect(loc('#status-footer')).to_contain_text('INCOMPLETE')
    click('#finding-categories button[data-filter="kind:Amount not checked"]')
    expect(loc('#result-rows')).to_contain_text('Date differs — amount not compared')
    click('#restart')
    expect(loc('#mapping')).to_be_hidden()
    expect(loc('#verdict')).to_be_empty()
    assert not errors, errors
    page.close()
    print(width, 'px: recipe, evidence, invalidation, drift, worker, SQL and reset passed')


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    print(browser.version)
    for width in (1366, 375):
        exercise(browser, width)
    browser.close()
