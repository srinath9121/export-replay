"""Optional browser check using openpyxl-generated synthetic workbooks (no user data)."""
import csv
import io
import json
import os
from pathlib import Path
from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parent
HTML=ROOT.parents[1]/'vercel-demo/public/workbench-preview.html'
config=json.loads((ROOT.parents[1]/'vercel.json').read_text())
policy={x['key']:x['value'] for x in config['headers'][1]['headers']}
url='http://127.0.0.1:8767/workbench-preview.html'
def workbook(amount,formula=False,multiple=True):
    w=Workbook();s=w.active;s.title='Invoices';s.append(['Monthly sales']);s.append(['supplier_id','invoice_id','invoice_date','invoice_amount'])
    s.append(['SUP-A','0007','2026-12-08',118]);s.append(['SUP-B','0007','2026-12-08', '=1+1' if formula else amount])
    s['D4'].number_format='0.00'
    if multiple:w.create_sheet('Other').append(['Not selected',99.99])
    b=io.BytesIO();w.save(b);return b.getvalue()
def payload(name,data):return {'name':name,'mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':data}
def exercise(browser,width):
    page=browser.new_page(viewport={'width':width,'height':844},has_touch=width<820,is_mobile=width<820)
    page.set_default_timeout(12000);errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    def serve(route):
        if route.request.url==url and route.request.is_navigation_request():route.fulfill(path=HTML,headers=policy,content_type='text/html')
        else:errors.append(route.request.url);route.abort()
    page.route('**/*',serve);page.goto(url+'#workspace');loc=page.locator
    def choose(role,data):
        loc('#'+role+'-file').set_input_files(payload(role+'.xlsx',data))
        expect(loc('#'+role+'-workbook')).to_be_visible()
        loc('#'+role+'-sheet').select_option('Invoices')
        expect(loc('#'+role+'-preview')).to_contain_text('SUP-B')
    expect(loc('#step-files')).to_have_attribute('aria-current','step')
    assert loc('#original-file').bounding_box()['y'] < loc('#use-example').bounding_box()['y']
    # On ordinary workbooks, no sheet selection or preview clicks are required.
    for role,amount in [('original',500.01),('report',500.02)]:
        loc('#'+role+'-file').set_input_files(payload(role+'.xlsx',workbook(amount,multiple=False)))
    expect(loc('#mapping')).to_be_visible()
    expect(loc('#step-columns')).to_have_attribute('aria-current','step')
    for role in ['original','report']:
        expect(loc('#'+role+'-meta')).to_contain_text('2 rows')
        expect(loc('#'+role+'-meta')).to_contain_text('Header row 2 (1 earlier rows excluded)')
        expect(loc('#'+role+'-sheet-preview')).to_be_hidden()
        expect(loc('#'+role+'-preview')).to_contain_text('SUP-B')
    expect(loc('#run')).to_be_enabled()
    loc('#run').click();expect(loc('#shared-basis')).to_have_attribute('aria-invalid','true');expect(loc('#results')).to_be_hidden()
    # Re-select a multi-sheet file: choose one worksheet, but do not click preview.
    choose('original',workbook(500.01));expect(loc('#mapping')).to_be_visible()
    loc('#column-editor').evaluate('e=>e.open=true')
    for role in ['original','report']:
        loc('#'+role+'-scope').select_option('supplier_id')
    loc('#shared-basis').select_option('gross')
    loc('#confirm-map').check();expect(loc('#run')).to_be_enabled()
    with page.expect_download() as r:loc('#recipe-save').click()
    recipe=r.value.path().read_bytes();assert json.loads(recipe)['version']==2
    loc('#run').click();expect(loc('#results')).to_be_visible();expect(loc('#delta-total')).to_have_text('₹0.01');expect(loc('#file-label')).to_contain_text('Invoices')
    loc('#download-summary').click()
    with page.expect_download() as r:loc('#download-top').click()
    result=list(csv.DictReader(io.StringIO(r.value.path().read_bytes().decode('utf-8-sig'))))
    assert len(result)==1 and result[0]['original_lines']=='4' and result[0]['report_lines']=='4'
    assert result[0]['difference_paise']=='1' and result[0]['original_sheet']==result[0]['report_sheet']=='Invoices'
    loc('#download-summary').click()
    with page.expect_download() as x:loc('#download-top-xlsx').click()
    report=load_workbook(io.BytesIO(x.value.path().read_bytes()),read_only=True,data_only=False)
    assert report.sheetnames==['Summary','Findings']
    summary=dict(report['Summary'].values)
    assert summary['Verdict']=='FAIL' and summary['Net difference (paise)']=='1'
    sheet=report['Findings'];entries=list(sheet.values);idx={name:i for i,name in enumerate(entries[0])}
    assert entries[1][idx['invoice_id']]=='0007' and entries[1][idx['difference_paise']]==1
    assert entries[1][idx['original_sheet']]=='Invoices' and entries[1][idx['original_lines']]=='4'
    assert all(cell.data_type!='f' for ws in report for row in ws for cell in row)
    report.close()

    page.reload();choose('original',workbook(500.01));choose('report',workbook(500.02))
    loc('#recipe-file').set_input_files({'name':'setup.json','mimeType':'application/json','buffer':recipe})
    expect(loc('#recipe-status')).to_contain_text('Recipe loaded');expect(loc('#run')).to_be_enabled()
    loc('#confirm-map').check();loc('#run').click();expect(loc('#delta-total')).to_have_text('₹0.01')
    loc('#edit-files').click();choose('report',workbook(500.02,formula=True))
    loc('#column-editor').evaluate('e=>e.open=true')
    for role in ['original','report']:
        loc('#'+role+'-scope').select_option('supplier_id')
    loc('#shared-basis').select_option('gross')
    loc('#confirm-map').check();loc('#run').click();expect(loc('#error')).to_contain_text('Formula in mapped field');expect(loc('#results')).to_be_hidden()
    # Mixed XLSX/CSV input preserves the same verification and worksheet provenance.
    loc('#report-file').set_input_files({'name':'report.csv','mimeType':'text/csv','buffer':b'supplier_id,invoice_id,invoice_date,invoice_amount\nSUP-A,0007,2026-12-08,118\nSUP-B,0007,2026-12-08,500.02\n'})
    expect(loc('#report-preview')).to_contain_text('SUP-B')
    loc('#column-editor').evaluate('e=>e.open=true')
    for role in ['original','report']:
        loc('#'+role+'-scope').select_option('supplier_id')
    loc('#shared-basis').select_option('gross')
    loc('#confirm-map').check();loc('#run').click();expect(loc('#delta-total')).to_have_text('₹0.01')
    loc('#download-summary').click()
    with page.expect_download() as r:loc('#download-top').click()
    mixed=list(csv.DictReader(io.StringIO(r.value.path().read_bytes().decode('utf-8-sig'))))
    assert mixed[0]['original_lines']=='4' and mixed[0]['report_lines']=='3' and mixed[0]['original_sheet']=='Invoices' and mixed[0]['report_sheet']==''
    # Native Excel 99.99 may be stored as 99.98999999999999; require
    # explicit approval, then still detect the genuine one-paisa difference.
    page.reload()
    for role,amount in [('original',99.99),('report',100.00)]:
        loc('#'+role+'-file').set_input_files(payload(role+'.xlsx',workbook(amount,multiple=False)))
    expect(loc('#mapping')).to_be_visible()
    loc('#column-editor').evaluate('e=>e.open=true')
    for role in ['original','report']:
        loc('#'+role+'-scope').select_option('supplier_id')
    loc('#shared-basis').select_option('gross')
    loc('#confirm-map').check();loc('#run').click()
    expect(loc('#precision-review')).to_be_visible();expect(loc('#precision-preview')).to_contain_text('99.98999999999999')
    expect(loc('#precision-preview')).to_contain_text('99.99');expect(loc('#results')).to_be_hidden()
    proposed_value=loc('#precision-preview .precision-values > div:last-child b').first
    assert proposed_value.inner_text()=='99.99'
    assert proposed_value.bounding_box()['x']+proposed_value.bounding_box()['width']<=width
    with page.expect_download() as r:loc('#precision-download').click()
    proposed=list(csv.DictReader(io.StringIO(r.value.path().read_bytes().decode('utf-8-sig'))))
    assert proposed==[{'cell':'Original / Invoices!D4','stored_amount':'99.98999999999999','approved_amount':'99.99'}]
    loc('#precision-cancel').click();expect(loc('#precision-review')).to_be_hidden();expect(loc('#results')).to_be_hidden()
    loc('#run').click();expect(loc('#precision-review')).to_be_visible();expect(loc('#results')).to_be_hidden()
    loc('#shared-basis').select_option('net');expect(loc('#precision-review')).to_be_hidden();expect(loc('#confirm-map')).not_to_be_checked()
    loc('#shared-basis').select_option('gross');loc('#confirm-map').check();loc('#run').click();expect(loc('#precision-review')).to_be_visible()
    loc('#precision-approve').click();expect(loc('#results')).to_be_visible()
    expect(loc('#delta-total')).to_have_text('₹0.01');expect(loc('#precision-result-note')).to_contain_text('with your approval')
    loc('[data-tab="evidence"]').click()
    with page.expect_download() as x:loc('#download-xlsx').click()
    report=load_workbook(io.BytesIO(x.value.path().read_bytes()),read_only=True,data_only=False)
    assert list(report['Amount adjustments'].values)[1]==('Original / Invoices!D4','99.98999999999999','99.99')
    assert dict(report['Summary'].values)['Approved amount adjustments']=='1'
    report.close()
    loc('#edit-files').click()
    loc('#shared-basis').select_option('untaxed')
    expect(loc('#precision-review')).to_be_hidden()
    assert not errors,errors
    if width<820:assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    print(f'XLSX Chromium {width}px: selection, recipe roundtrip, worksheet-row evidence, exact paisa, formula refusal and egress passed')
    page.close()
if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM'))
        for width in [1440,375]:exercise(browser,width)
        browser.close()
