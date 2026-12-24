from pipeline.config import Config

TEMPLATE = r'''
_orig_upload = upload_file

def upload_file(sel, path):
    try:
        return _orig_upload(sel, path)
    except Exception:
        clear_dialog()
        time.sleep(0.5)
        return _orig_upload(sel, path)

def click_text(label):
    ok = js("(() => { const b=Array.from(document.querySelectorAll('button')).find(e=>(e.innerText||'').trim()==='%s'); if(b){b.click();return true;} return false; })()" % label)
    time.sleep(0.5)
    return ok

def staged_title():
    t = js("(() => { const m=document.body.innerText.match(/^(.*?\\.mp4)/m); return m?m[1]:null; })()")
    return t[:-4] if t else None

def resume_or_discard(current_title):
    if not js("document.body.innerText.includes('wasn\\u2019t saved') || document.body.innerText.includes(\"wasn't saved\")"):
        return
    staged = staged_title()
    if staged == current_title:
        click_text("Continue")
    else:
        click_text("Discard")
    time.sleep(1)

def ensure_form(title):
    clear_dialog()
    if js("!!document.querySelector('input[type=file][accept=\"video/*\"]')"):
        return True
    resume_or_discard(title)
    if js("!!document.querySelector('input[type=file][accept=\"video/*\"]')"):
        return True
    for label in ["Select video", "Replace", "Upload"]:
        click_text(label)
        clear_dialog()
        if js("!!document.querySelector('input[type=file][accept=\"video/*\"]')"):
            return True
    return False

def set_caption(caption):
    if not js("(() => { const e=document.querySelector('[contenteditable=\"true\"]'); if(e){e.focus();return true;} return false; })()"):
        return False
    press_key("A", 2)
    time.sleep(0.3)
    cdp("Input.insertText", text=caption)
    time.sleep(1)
    val = js("(() => { const e=document.querySelector('[contenteditable=\"true\"]'); return e?e.innerText:null; })()")
    return bool(val) and val.replace('\u00a0',' ').strip() == caption.replace('\u00a0',' ').strip()

def set_schedule_now():
    js("(() => { const l=Array.from(document.querySelectorAll('label')).find(e=>(e.innerText||'').trim()==='Now'); if(!l) return false; const i=l.querySelector('input[type=radio]'); if(i && !i.checked) i.click(); return true; })()")

def set_visibility_everyone():
    sel = '[data-e2e="video_visibility_container"] button[role="combobox"]'
    cur = js("(() => { const c=document.querySelector('%s'); return c?c.innerText.trim():null; })()" % sel)
    if cur and cur != 'Everyone':
        js("(() => { const c=document.querySelector('%s'); if(c) c.click(); })()" % sel)
        time.sleep(0.6)
        js("(() => { const b=Array.from(document.querySelectorAll('[role=\"option\"],li,button')).find(e=>(e.innerText||'').trim()==='Everyone'); if(b) b.click(); })()")
        time.sleep(0.5)

def wait_for_upload():
    for _ in range(90):
        st = js("(() => { const e=document.querySelector('[contenteditable=\"true\"]'); return {editor:!!e, uploaded:document.body.innerText.includes('Uploaded')}; })()")
        if st.get('editor') and st.get('uploaded'):
            return True
        time.sleep(1)
    return False

def scroll_and_wait_checks():
    js("window.scrollTo(0, document.body.scrollHeight)")
    time.sleep(1)
    for _ in range(__MUSIC_WAIT__):
        st = js("(() => { const t=document.body.innerText; return {music:t.includes('No issues found'), checking:t.includes('Checking in progress')}; })()")
        if st.get('music') or not st.get('checking'):
            break
        time.sleep(1)
    js("window.scrollTo(0, document.body.scrollHeight)")
    time.sleep(0.5)

def click_post():
    js("window.scrollTo(0, document.body.scrollHeight)")
    time.sleep(0.5)
    btn = js("(() => { let b=document.querySelector('button[data-e2e=\"post_video_button\"]'); if(!b) b=Array.from(document.querySelectorAll('button')).find(e=>/^(Post|Create post)$/i.test((e.innerText||'').trim())); if(!b) return {found:false}; b.scrollIntoView({block:'center'}); return {found:true,disabled:b.disabled}; })()")
    if not btn.get('found') or btn.get('disabled'):
        return False
    js("(() => { let b=document.querySelector('button[data-e2e=\"post_video_button\"]'); if(!b) b=Array.from(document.querySelectorAll('button')).find(e=>/^(Post|Create post)$/i.test((e.innerText||'').trim())); if(b) b.click(); return !!b; })()")
    clear_dialog()
    return True

def confirm_post_now():
    for _ in range(15):
        if js("(() => { const b=Array.from(document.querySelectorAll('button')).find(e=>(e.innerText||'').trim()==='Post now'); if(b){b.click();return true;} return false; })()"):
            clear_dialog()
            return True
        time.sleep(1)
    return False

def wait_for_posted():
    for _ in range(40):
        clear_dialog()
        time.sleep(1)
        s = js("({url:location.href, text:document.body.innerText.slice(0,500)})")
        t = (s.get('text') or '').lower()
        if '/tiktokstudio/content' in (s.get('url') or '') or any(k in t for k in ['being uploaded','upload complete','successfully uploaded','post successful','posted successfully']):
            return True
    return False

tabs = list_tabs()
tab = next((t for t in tabs if 'tiktok.com' in (t.get('url') or '')), None)
if tab:
    switch_tab(tab.get('target_id') or tab.get('targetId'))
else:
    new_tab("https://www.tiktok.com/tiktokstudio/upload")
goto_url("https://www.tiktok.com/tiktokstudio/upload")
wait_for_load()
time.sleep(2)

if 'login' in js("location.href") or js("document.body.innerText.includes('Log in') && document.body.innerText.includes('Sign up')"):
    print("FATAL: NOT_LOGGED_IN — log into TikTok Studio in Chrome")
    raise SystemExit

js("window.onbeforeunload = null")
for label in ["Got it", "Not now"]:
    click_text(label)

items = json.loads(base64.b64decode("__ITEMS_B64__").decode('utf-8'))
pacing = __PACING__
dry_run = __DRY_RUN__
budget = __BUDGET__

def process(item):
    title, path, caption = item["title"], item["path"], item["caption"]
    clear_dialog()
    resume_or_discard(title)
    if staged_title() != title:
        if not ensure_form(title):
            return "FAIL_NO_FORM"
        upload_file('input[type=file][accept="video/*"]', path)
        if not wait_for_upload():
            return "FAIL_NOT_READY"
        clear_dialog()
        resume_or_discard(title)
    if not set_caption(caption):
        return "FAIL_CAPTION"
    set_schedule_now()
    set_visibility_everyone()
    scroll_and_wait_checks()
    if dry_run:
        return "DRY_RUN"
    if not click_post():
        return "FAIL_POST_NOT_CLICKED"
    confirm_post_now()
    return "POSTED" if wait_for_posted() else "UNKNOWN"

for item in items:
    title = item["title"]
    if budget <= 0:
        print("RESULT|%s|DAILY_LIMIT_REACHED" % title)
        continue
    status = "UNKNOWN"
    for attempt in range(2):
        try:
            status = process(item)
        except Exception as ex:
            status = "FAIL_EXCEPTION:%s" % str(ex)[:120]
        if status in ('POSTED', 'UNKNOWN', 'DRY_RUN'):
            break
        time.sleep(2)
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
        .replace("__MUSIC_WAIT__", str(cfg.music_wait))
        .replace("__DRY_RUN__", "True" if dry_run else "False")
        .replace("__BUDGET__", str(budget))
    )
