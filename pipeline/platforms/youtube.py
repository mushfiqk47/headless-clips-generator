from pipeline.config import Config

TEMPLATE = r'''
def wait_sel(sel, seconds=30):
    for _ in range(seconds):
        if js("!!document.querySelector('%s')" % sel):
            return True
        time.sleep(1)
    return False

def click_sel(sel):
    return js("(() => { const e=document.querySelector('%s'); if(!e) return false; e.click(); return true; })()" % sel)

def fill_textbox(sel, text):
    if not js("(() => { const e=document.querySelector('%s'); if(!e) return false; e.focus(); return true; })()" % sel):
        return False
    press_key("A", 2)
    time.sleep(0.2)
    cdp("Input.insertText", text=text)
    time.sleep(0.4)
    js("(() => { const e=document.querySelector('%s'); if(e){e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true}));} })()" % sel)
    return True

tabs = list_tabs()
tab = next((t for t in tabs if 'studio.youtube.com' in (t.get('url') or '')), None)
if tab:
    switch_tab(tab.get('target_id') or tab.get('targetId'))
else:
    new_tab("https://studio.youtube.com")
goto_url("https://studio.youtube.com")
wait_for_load()
time.sleep(3)

if 'accounts.google.com' in (js("location.href") or ""):
    print("FATAL: NOT_LOGGED_IN — sign into YouTube Studio in Chrome")
    raise SystemExit

items = json.loads(base64.b64decode("__ITEMS_B64__").decode('utf-8'))
pacing = __PACING__
dry_run = __DRY_RUN__
budget = __BUDGET__

def process(item):
    title, path, caption = item["title"], item["path"], item["caption"]
    clear_dialog()
    if not click_sel("#create-icon") and not click_sel("ytcp-button#create-icon"):
        return "FAIL_NO_CREATE"
    time.sleep(1)
    js("(() => { const i=Array.from(document.querySelectorAll('tp-yt-paper-item')).find(e=>(e.innerText||'').includes('Upload videos')); if(i) i.click(); })()")
    if not wait_sel('input[type=file]', 20):
        return "FAIL_NO_INPUT"
    upload_file('input[type=file]', path)
    if not wait_sel('#title-textarea #textbox', __UPLOAD_WAIT__):
        return "FAIL_NOT_READY"
    fill_textbox('#title-textarea #textbox', title[:95])
    fill_textbox('#description-textarea #textbox', caption)
    js("(() => { const r=document.querySelector('tp-yt-paper-radio-button[name=\"VIDEO_MADE_FOR_KIDS_NOT_MFK\"]'); if(r) r.click(); })()")
    for _ in range(3):
        time.sleep(1)
        if not click_sel('#next-button'):
            return "FAIL_NEXT"
    time.sleep(1)
    js("(() => { const r=document.querySelector('tp-yt-paper-radio-button[name=\"PUBLIC\"]'); if(r) r.click(); })()")
    if dry_run:
        return "DRY_RUN"
    if not click_sel('#done-button'):
        return "FAIL_PUBLISH_CLICK"
    for _ in range(60):
        time.sleep(1)
        t = js("document.body.innerText") or ""
        if "Video published" in t or "Published" in t or "Checks complete" in t:
            return "POSTED"
    return "UNKNOWN"

for item in items:
    title = item["title"]
    if budget <= 0:
        print("RESULT|%s|DAILY_LIMIT_REACHED" % title)
        continue
    status = "UNKNOWN"
    for _ in range(2):
        try:
            status = process(item)
        except Exception as ex:
            status = "FAIL_EXCEPTION:%s" % str(ex)[:120]
        if status in ('POSTED', 'UNKNOWN', 'DRY_RUN'):
            break
        goto_url("https://studio.youtube.com")
        wait_for_load()
        time.sleep(3)
    print("RESULT|%s|%s" % (title, status))
    if status == 'POSTED':
        budget -= 1
    time.sleep(pacing)
'''


def build_script(cfg: Config, items_b64: str, pacing: int, dry_run: bool, budget: int) -> str:
    return (
        TEMPLATE
        .replace("__ITEMS_B64__", items_b64)
        .replace("__PACING__", str(pacing))
        .replace("__UPLOAD_WAIT__", str(cfg.yt_upload_wait))
        .replace("__DRY_RUN__", "True" if dry_run else "False")
        .replace("__BUDGET__", str(budget))
    )
