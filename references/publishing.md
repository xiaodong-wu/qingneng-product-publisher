# Facebook publishing

Target: https://www.facebook.com/profile.php?id=61587766500345

## Browser plugin

Use the Codex browser plugin (`unified-computer-use`, exposed through `mcp__cua_repl`) and its
Chrome browser-extension connection. Reuse the existing authenticated browser session. Discover
the available browser through the current tool interface, confirm the connection is extension-backed,
and follow its returned documentation for setup, observations, file uploads and interactions.
Do not hard-code browser/tab IDs, import legacy runtimes or invent methods.

Use this plugin for Facebook identity/permission checks, history reconciliation, composer input,
image upload, preview, final submission and published-post/permalink verification. Its documented
Playwright/locator methods are allowed through the plugin. Do not substitute a Facebook publishing
connector, Graph API/direct HTTP submission, standalone Playwright/CDP, or OS automation.
If the extension is unavailable, disconnected, or browser control is disabled, stop and report
that the user must connect/enable the browser plugin; do not silently switch publishing routes.

Official product research through public read-only endpoints and Google Sheets connector
reporting keep their existing workflows. This browser requirement does not start a publishing run.

### Choose the Chrome session and tab

Reuse the plugin's current Chrome extension binding when there is one. To discover a binding
on a scheduled run, start with a standalone `const state = await cua.getState()` call. Read the
returned instructions before using the following selection logic. Keep the inventory in the plugin session.

```js
const target = new URL('https://www.facebook.com/profile.php?id=61587766500345');
function isTargetTimeline(tab) {
  let url;
  try { url = new URL(tab.url); } catch { return false; }
  return url.origin === target.origin && url.pathname === target.pathname
    && url.searchParams.getAll('id').length === 1
    && url.searchParams.get('id') === target.searchParams.get('id')
    && !url.searchParams.has('sk') && !url.hash;
}
const extensions = state.browsers.filter(b => b.type === 'extension'
  && (b.family ? b.family.toLowerCase() === 'chrome' : /^(Google )?Chrome$/i.test(b.name ?? '')));
const withTarget = extensions.filter(b => b.tabs.some(isTargetTimeline));
const selected = extensions.length === 1 ? extensions[0]
  : withTarget.length === 1 ? withTarget[0] : undefined;
```

If no Chrome extension is returned, distinguish an inventory error from a disconnected
extension using the plugin's troubleshooting instructions. If several Chrome profiles still
qualify, use an explicitly designated profile or ask which profile to connect. Use the
selected browser's returned ID for the rest of the run. Reuse a single matching timeline
when free. If no such tab exists, several match, or a tab has someone else's draft, open a
dedicated tab at the target URL in that same browser. An empty tab list is normal.

If navigation times out, inspect the tab already opened in this browser. Reacquire its current
handle if stale. Wait for a recognizable page heading, composer or login prompt before deciding
what loaded. Recover observations on the same tab before repeating any action. Keep unrelated
tabs, profile names and transient IDs out of saved evidence.

## Identity

Match exact page ID, visible company/page name, active composer identity, and create-post action.
A URL alone does not prove the active author. Save observations and screenshot to
`evidence/facebook-preflight.json`. Do not assume the visible name from the Chinese skill title.

On the exact target timeline, read the page heading. A notice offering to switch to the
named page means the current actor still needs switching, even when the heading is correct.
Use the switch in that notice, not a switch in a comment thread. On the ready timeline open
the page's create-post control and compare the author **inside that composer** with the
observed page name before entering copy. If the composer author's profile link or the active
account's navigation exposes a Facebook page ID, compare that ID too. A different ID after
switching blocks submission. Use the page ID from that identity control, never a Business
Suite asset ID, ad account ID or the timeline URL copied as proof of the active account.
Record these observations in the [preflight evidence](run-contract.md#evidencefacebook-preflightjson).

If already authenticated and the target page explicitly offers to switch to its own identity,
click once; if a confirmation dialog names the same destination, confirm once. Reopen the exact
URL and verify identity/permission. This is one two-step sequence. Stop if switching is still
requested, an account chooser appears, or credentials, MFA, CAPTCHA, checkpoint, permission, or
ambiguous identity blocks progress. Never substitute a personal profile or another page.

## Submit and verify

1. Revalidate artifacts, recheck history per [publication-history.md](publication-history.md), and recheck author/target.
2. Scope actions to the active composer or settings dialog. Resolve controls from the current
   accessible role and displayed label (e.g. 分享新鲜事 / What's on your mind, 下一页 / Next).
   After a dialog changes, discard old element indices. If several controls match, narrow the
   scope and inspect the current view before acting. Paste exact `facebook.txt`. Follow the
   plugin's file-upload instructions, start listening for the file chooser before activating
   Photos/video, and select only `social-upload.jpg`. Wait until its thumbnail renders and the
   next action is enabled. After an upload timeout inspect the attachment before selecting it again.
3. Inspect the rendered preview for complete text, correct image and page author. New posts
   must contain no website links in the copy/image and no website link-preview card. Check the
   actual AI disclosure control and current platform requirements. Leave a genuinely optional
   AI label **off by default**. When disclosure is required, provide it truthfully and enable
   the required setting. Do not disable a mandatory disclosure or remove a platform-applied
   label. If the distinction cannot be established, stop and report it. Save the observed
   requirement, control state and reason in the preflight evidence, not a guessed default.
4. In the final publishing view, verify the intended page, exact preview, public audience,
   immediate posting and Facebook-only destination. Distinguish the enabled Post / 发帖 button
   from a heading with the same text, Next, Save draft, or Boost. Run
   `update_manifest.py ... --channel facebook --status pending --submission-started --history HISTORY_JSON`.
   It must succeed before final submit. It records immutable batch hashes.
5. Click final publish once. A posting indicator, unchanged dialog, timeout, or optional
   call-button prompt can follow a successful click. Dismiss an optional offer using its skip
   action and inspect the target timeline. If the result remains unclear use reconciliation below.
6. Find the post on the target timeline/published list; verify author ID, text, image, timestamp,
   and published state (not draft/scheduled). Save screenshot and canonical public permalink.
   Read the timestamp link **inside the matching post**. If its URL is abbreviated in the
   accessibility view, read that link's `href` through the plugin. Verify the story and page
   identity, discard tracking parameters, and reopen the permalink. Expand the body there and
   compare the attached picture with the frozen image. Record anonymous access separately from authenticated verification;
   never claim anonymous verification when Facebook requires login.
7. Save `evidence/facebook-published.json`; record `published --url URL --evidence JSON`.

If uncertain, record `uncertain` and inspect published posts, drafts, scheduled content,
notifications, and the correct date range. Reconcile an existing post into this run. A second
and final submission requires concrete evidence of absence in
`evidence/facebook-reconciliation.json`, passed as `--reconciliation JSON`. If absence cannot
be established, stop as uncertain. Never retry speculatively, downgrade a published status,
delete successful posts, or republish because reporting failed.

Facebook can apply its own labels even with the optional setting off. Metadata cleanup and
wording changes cannot guarantee otherwise. An automatic label is not publication failure and
does not justify deleting/reposting. Record an observed automatic label separately from the
creator's optional disclosure setting; never claim the post is unlabelled without verification.
