# Google verification (free) — step by step

Why: while the Google Cloud project is in **Testing**, only 100 hand-added test users can
sign in, and they are signed out every 7 days. Verification removes both limits.

Since 2026-10-31 the app's own sign-in asks only for permissions Google verifies **for
free** (no paid security audit):

| Scope | Used for |
|---|---|
| `openid`, `userinfo.email` | Show which account is connected |
| `gmail.send` | Send emails the user approved |
| `calendar.events` | Read and change calendar events (with approval) |
| `contacts.readonly` | Find people |
| `youtube.readonly` | Find songs to play |

`gmail.modify` (reading Gmail) is **not** requested by the app any more; it is
"restricted" and needs a yearly paid CASA audit. Users who want Gmail reading connect
their own Google project in the app (Connections → Google → "Use my own Google project").

## 1. A separate Google account for the project (free)
Make a new Google account just for the app (e.g. a "JARVIS developer" Gmail). In the
Cloud project: IAM & Admin → IAM → Grant access → add it as **Owner**. Later remove
the personal Gmail if you want. Do this first so everything below is owned by it.

## 2. Website on your own domain (free with GitHub Pages)
Google needs the homepage and privacy policy on a domain you own; `github.io` doesn't count.
1. In the public site repo (`h4harshill/jarvis`): Settings → Pages → Custom domain →
   e.g. `jarvis.h4harshill.com` → Save. Tick "Enforce HTTPS" when offered.
2. At the domain's DNS (Hostinger → Domains → DNS): add a **CNAME** record
   `jarvis` → `h4harshill.github.io`.
3. Prove you own the domain: https://search.google.com/search-console → Add property →
   Domain → `h4harshill.com` → add the **TXT** record it shows in Hostinger DNS → Verify.
   Use the same Google account as the Cloud project.

## 3. Branding page (Google Auth Platform → Branding)
- App name: the final name (rename first if it's changing — a rename after verification
  needs another review).
- Support email, app logo (120×120), homepage `https://jarvis.h4harshill.com/`,
  privacy policy `…/privacy.html`, terms `…/terms.html`.
- Authorized domain: `h4harshill.com`.

## 4. Data access (Google Auth Platform → Data access)
Make sure the list is exactly the scopes in the table above — remove `gmail.modify` if
it's still there. For each sensitive scope Google asks *why*; short answers:
- gmail.send: "Sends an email the user dictated, only after they approve the exact
  text in the app. The app cannot read mail."
- calendar.events: "Shows the user's events and adds/changes events they approve."
- contacts.readonly: "Finds the person the user names when sending a message."
- youtube.readonly: "Finds the song the user asks to play."

## 5. Demo video (unlisted YouTube link)
2–4 minutes, screen recording (QuickTime: File → New Screen Recording), English UI:
1. Open the app, Connections → Google → sign in; show the Google consent screen with
   the app name and the permissions (the URL bar must show the client ID).
2. Calendar: "what's on my calendar today", then add an event and approve it.
3. Send an email by voice; show the approval card, approve, show it in Gmail's Sent.
4. Find a contact; play a song (YouTube search).
5. Disconnect Google in the app.

## 6. Submit
Google Auth Platform → Audience → **Publish app** (moves to "In production"), then
Verification Center → **Submit for verification**, with the video link. Review usually
takes 2–6 weeks; Google emails questions — answer from the same account. Testing users
keep working meanwhile.

## After approval
Everyone can sign in, no 7-day sign-out. Rebuild and release the app (the bundled client
doesn't change). Don't add scopes later without a new review.

Put the approved Desktop OAuth JSON in the release build for each platform. For a macOS
build from source, save it as `src/shilex/resources/google_client.json` before packaging.
For Windows CI, set the `GOOGLE_CLIENT_JSON` GitHub Actions secret and set
`GOOGLE_PUBLISHER_OAUTH_APPROVED` to `true` as a repository Actions variable. Keep the
client file out of version control. After installing each build, open Connections and
verify that **Sign in with Google** opens the browser without asking for a local file.
