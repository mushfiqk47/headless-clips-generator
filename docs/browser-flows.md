# Browser flows and selectors

Use this when a script fails and needs repair. These are the flows that worked in the project's Chrome session; platforms change, so verify against the live DOM before assuming a selector still exists.

## browser-use / browser_harness basics

- Run scripts by piping Python into `browser-use`; helpers are pre-imported.
- First navigation in a fresh session should be `new_tab(url)`. The daemon keeps the active tab across separate CLI invocations, so later calls can use `goto_url(url)`.
- Useful helpers: `js(expr)`, `cdp(method, ...)`, `upload_file(selector, path)`, `fill_input(selector, text)`, `press_key(key, modifiers)`, `list_tabs()`, `switch_tab(target_id)`, `wait_for_load()`.
- `Input.insertText` bypasses framework listeners. For React-controlled fields, dispatch `input` + `change` and blur afterwards, or use `fill_input` for short text.
- Native dialogs: `cdp("Page.handleJavaScriptDialog", accept=True)` to leave/discard; `accept=False` to stay. Clear `window.onbeforeunload` before navigating away from a draft.

## TikTok Studio

URL: `https://www.tiktok.com/tiktokstudio/upload` (`studio.tiktok.com` does not resolve on this network). Login check: body contains "Log in" and "Sign up".

1. Ensure a file input exists: `input[type=file][accept="video/*"]`. If absent, click "Upload", then handle "Continue" / "Discard" for an unsaved draft.
2. Upload with `upload_file('input[type=file][accept="video/*"]', path)`.
3. Wait until a `[contenteditable="true"]` editor exists and the body says "Uploaded".
4. Set caption: focus editor, select all, `Input.insertText`, verify `innerText` matches.
5. Select the "Now" radio and set visibility to "Everyone" via `[data-e2e="video_visibility_container"] button[role="combobox"]`.
6. Scroll down and wait until the music check says "No issues found" or stops checking.
7. Click `button[data-e2e="post_video_button"]` (fallback: button text "Post" / "Create post").
8. Click the "Post now" confirmation if it appears.
9. Success: URL contains `/tiktokstudio/content`, or body contains an upload-success phrase.

## Instagram Reels

URL: profile from `PROFILE_URL`, e.g. `https://www.instagram.com/unknown77m5/`. Login check: body contains "Log in" and "Sign up". Account check: username appears in profile text.

Create flow:
1. Click the parent of `svg[aria-label="Post"]` in the left nav. The dialog is `[role="dialog"]` with text "Create new post".
2. File input: `input[accept*="video/mp4"]`. Upload with `upload_file`.
3. Upload complete when the dialog text contains "Crop", a "Next" control exists, and the video file input is gone.
4. Crop: click the parent of `svg[aria-label="Select crop"]`, then click the "Original" option. Next.
5. Edit screen: text includes "Cover photo" / "Trim". Click Next.
6. Caption screen: text includes "Add a caption..." and "New reel". Editor is `[contenteditable="true"][role="textbox"]`.
7. Commit caption: focus, select all, `Input.insertText`, dispatch `input` and `change`, blur. Verify `innerText` equals the caption and the counter near `/2,200` is non-zero.
8. Share button: `[role=button]` or `button` with text "Share"; wait until it exists and is not disabled.
9. Click Share. Success when dialog text includes "Your reel has been shared" / "Shared reel", or profile post count increases. Allow up to 80s.

Verification:
- Profile post count: match `(\d+)\s+posts?` in profile `body.innerText`.
- Reel captions: open the reel URL and read `body.innerText`; the first caption line appears after the username/audio header.
- Profile grid lazy-loads; scroll to `document.body.scrollHeight` repeatedly to load all reel links.

Editing a posted reel's caption:
- Open the reel → click parent of `svg[aria-label="More options"]` → click "Edit" → same caption editor → commit as above → click "Done".
- Use this to repair a verified post; do not re-upload it.

## Failure playbook

| Symptom | Likely cause | Action |
| --- | --- | --- |
| Script stalls right after start | Chrome remote-debugging approval pending | Ask user to approve Chrome popup; rerun |
| Instagram stuck at "Create new post" | File input not ready or dialog reset failed | Check `wait_input`, clear `onbeforeunload`, accept pending JS dialog, reset to profile |
| Caption saved without first line | Blank lines in caption | Use single newlines between non-empty lines |
| Caption empty after Share | `Input.insertText` did not commit | Dispatch input/change + blur; check counter before Share |
| Sharing spinner forever | Instagram processing | Wait for "Your reel has been shared", up to 80s |
| `UNKNOWN` but post is live | Share succeeded after timeout | Verify in profile; change ledger entry to `POSTED` |
| Duplicate post | Retried a live `UNKNOWN` | Verify in profile first; never blind retry |
