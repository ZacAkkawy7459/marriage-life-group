# Marriage Life Group

A single-page website for the Marriage Life Group monthly sessions (Salvation Army
outreach, first Monday of the month, run over a Facebook/Messenger video call).

One link is shared into the group chat. Everyone opens it on their own laptop while
the call runs, says whether they're leading or joining, picks the session for that
month, and works through seven tabs.

**Nothing leaves the device.** There is no server, no accounts, no email. Everything
anyone types is held in that person's own browser (`localStorage`). Four people on the
same link get four completely separate, private sessions. The only things that ever
leave a laptop are the two the person chooses: text they copy into the group chat from
the **Share** tab, and the PDF they export from the **Close** tab.

---

## Files

| File | What it is |
|---|---|
| `index.html` | The whole app — markup and logic. |
| `styles.css` | All styling, including the print/PDF stylesheet. |
| `sessions.js` | **The file you edit.** All 12 sessions' wording, plus the baked-in NLT scripture. |
| `sw.js` | Service worker, so the site works offline once loaded. |
| `tools/fetch-passages.py` | Build step that fetches scripture from the NLT API. You rarely need this. |

You only need the first four files to run the site. `tools/` is build-time only and
does not need to be deployed (deploying it is harmless).

---

## Editing the session wording

Open `sessions.js`. Everything a session says lives in the `SESSIONS` array in plain
text — premise, the four message beats, the four questions, the commitment prompt, the
closing words, the day-14 line, and any leader note. Change the words, save, and
redeploy (see below). No build step, no code knowledge needed.

You can also edit `MLG_META` at the top for the run sheet, the couple-time script, the
prefilled couple names on the Share tab, and the NLT attribution line.

**Do not hand-edit the `PASSAGES` block** (the part between the
`PASSAGES:GENERATED:START` / `END` markers). It's the scripture text, and the
highlight feature depends on it staying exactly as generated. To change scripture, see
below.

### The two Elyses

Two couples in the group share the name Elyse (Tristan & Elyse, and Zac & Elyse). The
app always shows the full couple label and never a first name alone. Keep it that way
in `MLG_META.couples` and anywhere you add names.

---

## Changing which scripture a session uses

The scripture is fetched once from Tyndale's [NLT API](https://api.nlt.to) and baked
into `sessions.js`, so the site works offline, ships no API key to the browser, and
never shifts underneath saved highlights.

You only need this if you want to **change a passage reference**. To do it:

1. Edit the `MANIFEST` list in `tools/fetch-passages.py` — each row is
   `(passageId, "Api Reference", "Display label")`. If you add a new passage id, also
   reference it from the matching session's `scripture: [...]` array in `sessions.js`.
2. Run the script with an API key (Python 3, no extra packages needed):

   ```bash
   python tools/fetch-passages.py --key YOUR_KEY
   ```

   Get a free key at <https://api.nlt.to> (Account → Register). The free tier is
   non-commercial, which this is. You can also use `--key TEST` for anonymous access
   (limited to 50 verses per request, 500 requests per day) — enough for this site.
3. The script rewrites only the `PASSAGES` block in `sessions.js`. Your session wording
   is untouched. Redeploy.

The API key is **only** used by this script on your machine. It is never written into
`sessions.js` and never reaches the browser. `.gitignore` is set up so common key files
aren't committed — never paste a key into a tracked file.

---

## Running it locally

Any static file server works. With Python:

```bash
python -m http.server 8765
```

Then open <http://localhost:8765>. (Opening `index.html` directly as a `file://` also
works, except the offline service worker, which needs `http`.)

---

## Deploying to GitHub Pages

This is a static site, so GitHub Pages hosts it for free. One-time setup:

1. **Create the repository.** On <https://github.com> click **New**, name it
   (e.g. `marriage-life-group`), keep it Public (Pages is free for public repos), and
   create it — no README, since you already have one.

2. **Push these files.** In this folder:

   ```bash
   git init
   git add .
   git commit -m "Marriage Life Group site"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/marriage-life-group.git
   git push -u origin main
   ```

3. **Turn on Pages.** In the repo on GitHub: **Settings → Pages**. Under *Build and
   deployment*, set **Source: Deploy from a branch**, **Branch: `main`**, **Folder:
   `/ (root)`**, and **Save**.

4. **Get the link.** After a minute, the Pages section shows your URL:
   `https://YOUR-USERNAME.github.io/marriage-life-group/`. That's the link to share into
   the group chat.

### Updating it later

After editing `sessions.js` (or anything else):

```bash
git add .
git commit -m "Update session wording"
git push
```

Pages redeploys automatically in a minute or two. If you don't see the change, do a
hard refresh (Ctrl+F5) — the service worker caches the old version until then. If you
change the app files and want everyone to get the update immediately, bump the `CACHE`
name in `sw.js` (e.g. `mlg-v1` → `mlg-v2`).

---

## Notes

- **Leader vs joining in** is asked once per session and stored per session, so a
  mid-session refresh doesn't re-ask. There's a **Switch** control in the footer if
  someone picked wrong.
- **Start this session fresh** (footer) clears just the current session on this device.
  **Clear everything** clears all sessions on this device, behind a confirm.
- Highlights, notes and answers persist month to month. By session 12 the browser holds
  the whole year, which is what makes **Export the year** possible.
- Scripture is New Living Translation, used by permission under Tyndale's non-commercial
  terms. The attribution appears in the site footer and on the back page of every PDF.
