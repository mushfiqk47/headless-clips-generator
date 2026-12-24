from pipeline.config import Config

TEMPLATE = r'''
def dialog_text():
    return js("(() => { const d=document.querySelector('[role=dialog]'); return d?d.innerText:''; })()") or ""

def wait_for_text(needle, seconds=60):
    for _ in range(seconds):
        if needle in dialog_text():
            return True
        time.sleep(1)
    return False

def click_text(label):
    return js("(() => { const d=document.querySelector('[role=dialog]')||document; const e=Array.from(d.querySelectorAll('button,[role=button],div')).filter(x=>(x.innerText||'').trim()==='%s').pop(); if(!e) return false; e.click(); return true; })()" % label)

def click_icon_parent(label):
    return js("(() => { const d=document.querySelector('[role=dialog]')||document; const e=Array.from(d.querySelectorAll('[aria-label=\"%s\"]'))[0]; if(!e) return false; const p=e.closest('button,div[role=button],div'); if(!p) return false; p.click(); return true; })()" % label)

def set_caption(caption):
    sel = "[contenteditable=true][role=textbox]"
    if not js("(() => { const e=document.querySelector('%s'); if(e){e.focus();return true;} return false; })()" % sel):
        return False
    press_key("A", 2)
    time.sleep(0.3)
    cdp("Input.insertText", text=caption)
    time.sleep(0.5)
    # React only commits the caption after input/change events and blur.
    js("(() => { const e=document.querySelector('%s'); if(!e) return false; e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true})); e.blur(); return true; })()" % sel)
    time.sleep(1)
    val = js("(() => { const e=document.querySelector('%s'); return e?e.innerText:null; })()" % sel)
    return bool(val) and val.replace('\u00a0',' ').strip() == caption.replace('\u00a0',' ').strip()

def caption_registered():
    return js("(() => { const d=document.querySelector('[role=dialog]'); const t=d?d.innerText:''; const i=t.indexOf('/2,200'); if(i<0) return false; let j=i-1,n=0; while(j>=0 && t[j]>='0' && t[j]<='9'){j--;n++;} return n>0; })()")

def reset_to_profile():
    try:
        js("window.onbeforeunload = null")
        cdp("Page.handleJavaScriptDialog", accept=True)
    except Exception:
        pass
    try:
        goto_url("__PROFILE_URL__")
        wait_for_load()
    except Exception:
        pass
    time.sleep(2)
    t = js("document.body.innerText") or ""
    if "wasn't saved" in t or "wasn\u2019t saved" in t or "Discard" in t:
        click_text("Discard")
        time.sleep(1)

def wait_input(selector, seconds=20):
    for _ in range(seconds):
        if js("!!document.querySelector('%s')" % selector):
            return True
        time.sleep(1)
    return False

def is_upload_ready():
    st = js("(() => { const d=document.querySelector('[role=dialog]'); const t=d?d.innerText:''; const vin=!!document.querySelector('input[accept*=\"video/mp4\"]'); const next=Array.from(d?d.querySelectorAll('[role=button],button'):[]).some(e=>(e.innerText||'').trim()==='Next'); return {t:t,vin:vin,next:next}; })()")
    return 'Crop' in (st.get('t') or '') and st.get('next') and not st.get('vin')

def wait_upload_complete(seconds=__UPLOAD_WAIT__):
    for _ in range(seconds):
        if is_upload_ready():
            return True
        time.sleep(1)
    return False

def wait_share_enabled(seconds=60):
    for _ in range(seconds):
        btn = js("(() => { const d=document.querySelector('[role=dialog]'); const e=Array.from(d.querySelectorAll('button,[role=button]')).find(x=>(x.innerText||'').trim()==='Share'); return e?{found:true,disabled:!!e.disabled}:{found:false}; })()")
        if btn.get('found') and not btn.get('disabled'):
            return True
        time.sleep(1)
    return False

def post_count():
    return js("(() => { const m=document.body.innerText.match(/(\\d+)\\s+posts?/); return m?parseInt(m[1]):null; })()")

def wait_for_posted(baseline):
    # Sharing spinner can persist ~4 min; wait at least 80s for text or post-count delta.
    for _ in range(80):
        time.sleep(1)
        st = js("(() => { const d=document.querySelector('[role=dialog]'); const m=document.body.innerText.match(/(\\d+)\\s+posts?/); return {text:d?d.innerText:'', count:m?parseInt(m[1]):null, url:location.href}; })()")
        t = st.get('text') or ''
        if 'Your reel has been shared' in t or 'Shared reel' in t:
            return True
        if st.get('count') is not None and baseline is not None and st['count'] > baseline:
            return True
        if '/p/' in (st.get('url') or '') or '/reel/' in (st.get('url') or ''):
            return True
    return False

tabs = list_tabs()
tab = next((t for t in tabs if 'instagram.com' in (t.get('url') or '')), None)
if tab:
    switch_tab(tab.get('target_id') or tab.get('targetId'))
else:
    new_tab("__PROFILE_URL__")
goto_url("__PROFILE_URL__")
wait_for_load()
time.sleep(3)

body = js("document.body.innerText")
if js("document.body.innerText.includes('Log in') && document.body.innerText.includes('Sign up')"):
    print("FATAL: NOT_LOGGED_IN — log into Instagram in Chrome")
    raise SystemExit
if "__USERNAME__" not in (body or ""):
    print("FATAL: ACCOUNT_MISMATCH — expected __USERNAME__")
    raise SystemExit

items = json.loads(base64.b64decode("__ITEMS_B64__").decode('utf-8'))
pacing = __PACING__
dry_run = __DRY_RUN__
budget = __BUDGET__

def process(item):
    title, path, caption = item["title"], item["path"], item["caption"]
    reset_to_profile()
    clear_dialog()
    baseline = post_count()
    if not js("(() => { const e=Array.from(document.querySelectorAll('svg[aria-label=\"Post\"]'))[0]; if(!e) return false; e.closest('div').click(); return true; })()"):
        return "FAIL_NO_CREATE"
    if not wait_for_text("Create new post", 20):
        return "FAIL_NO_DIALOG"
    if not wait_input('input[accept*="video/mp4"]', 20):
        return "FAIL_NO_INPUT"
    for up_try in range(2):
        try:
            upload_file('input[accept*="video/mp4"]', path)
        except Exception as ex:
            if up_try == 1:
                return "FAIL_UPLOAD:%s" % str(ex)[:80]
        for _ in range(30):
            if is_upload_ready():
                break
            time.sleep(1)
        if is_upload_ready():
            break
    if not wait_upload_complete():
        return "FAIL_NOT_READY"
    for _ in range(3):
        click_icon_parent("Select crop")
        time.sleep(1)
        if click_text("Original"):
            break
        time.sleep(1)
    else:
        return "FAIL_NO_ORIGINAL"
    time.sleep(1)
    if not click_text("Next") or not wait_for_text("Cover photo", 180):
        return "FAIL_NO_EDIT"
    if not click_text("Next") or not wait_for_text("Add a caption", 180):
        return "FAIL_NO_CAPTION"
    if not set_caption(caption):
        return "FAIL_CAPTION"
    for _ in range(12):
        if caption_registered():
            break
        time.sleep(0.5)
    else:
        return "FAIL_CAPTION_STATE"
    if not wait_share_enabled():
        return "FAIL_SHARE_DISABLED"
    if dry_run:
        return "DRY_RUN"
    if not click_text("Share"):
        return "FAIL_SHARE_CLICK"
    return "POSTED" if wait_for_posted(baseline) else "UNKNOWN"

for item in items:
    title = item["title"]
    if budget <= 0:
        print("RESULT|%s|DAILY_LIMIT_REACHED" % title)
        continue
    status = "UNKNOWN"
    for _ in range(3):
        try:
            status = process(item)
        except Exception as ex:
            status = "FAIL_EXCEPTION:%s" % str(ex)[:120]
        if status in ('POSTED', 'UNKNOWN', 'DRY_RUN'):
            break
        reset_to_profile()
        time.sleep(3)
    print("RESULT|%s|%s" % (title, status))
    if status == 'POSTED':
        budget -= 1
    time.sleep(pacing)
'''


def build_script(cfg: Config, items_b64: str, pacing: int, dry_run: bool, budget: int) -> str:
    if not cfg.ig_profile_url:
        raise RuntimeError("IG_PROFILE_URL is empty in .env")
    username = cfg.ig_profile_url.rstrip("/").split("/")[-1]
    return (
        TEMPLATE
        .replace("__ITEMS_B64__", items_b64)
        .replace("__PACING__", str(pacing))
        .replace("__UPLOAD_WAIT__", str(cfg.ig_upload_wait))
        .replace("__PROFILE_URL__", cfg.ig_profile_url)
        .replace("__USERNAME__", username)
        .replace("__DRY_RUN__", "True" if dry_run else "False")
        .replace("__BUDGET__", str(budget))
    )
