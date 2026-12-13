# Google OAuth: audit and release checklist

## Audit (BASE-004, 2026-11-03)

**What users saw:**
- "Access blocked: … has not completed the Google verification process"
- "This app is blocked"

**Classification:**

| Symptom | Cause | Kind |
|---|---|---|
| "Access blocked … not completed verification" | The OAuth app is in **Testing** and the user isn't on the test-user list (up to 100, added by hand) | Google configuration (owner) |
| "Google hasn't verified this app" warning | Sensitive scopes requested by an unverified app | Needs verification (owner + Google) |
| "This app is blocked" | Seen with restricted scopes (`gmail.modify`) on an unverified app | Scope choice (code) + verification |
| Test users signed out after 7 days | Refresh tokens expire after 7 days in Testing | Expected until published |

The app doesn't log Google's exact error codes yet (BASE-008), so this table is built from the messages, not from codes.

## Inventory (GOOG-001)

**Scopes the app's built-in client requests** (`integrations/google/auth.py`, `SCOPES`):
- `openid`
- `userinfo.email`
- `gmail.send`
- `calendar.events`
- `contacts.readonly`
- `youtube.readonly`

**Own-project client** (`FULL_SCOPES`): the above plus `gmail.modify` (restricted).

**Implementation:**
- Installed-app flow through the system browser (google-auth-oauthlib), with a loopback redirect.
- Tokens are kept in the OS keychain.
- Several accounts (up to 5).

**Status:** the app supports Google Connections with a personal Desktop OAuth project.
Production sign-in without JSON import needs an approved publisher client in the build.

**Safe to restore?** Yes, technically: no embedded WebView, and no secret treated as truly secret. But first:
1. **MAIL-001:** the data boundary.
2. **GOOG-020:** per-capability consent.
3. **GOOG-010:** re-check the scope classes against Google's current docs.

## Technical work (code)

- [ ] GOOG-010: re-check the scope classes in the official docs (cite the date).
- [ ] GOOG-020/021: per-capability incremental consent and revocation.
- [ ] GOOG-022: tests for PKCE, state and exact redirect checks.
- [ ] MAIL-001: data boundary before restoring.
- [ ] BASE-008: log Google's error codes (redacted).

## Owner-only work (Google Cloud Console; never done by an agent)

- [ ] Separate dev/test and production Google Cloud projects. Move the admin role off the personal Gmail account to a dedicated account.
- [ ] Branding: app name (after the rename?), logo, home page and privacy policy on an owned, verified domain (Search Console), support email.
- [ ] Data access: list exactly the scopes the code requests, with a justification for each.
- [ ] Demo video of the consent screen and every scope in use.
- [ ] Publish the app → submit for verification → answer the reviewers.
- [ ] Workspace admin policies: some organisations block unverified apps. Document this for users.

**Costs:** verification itself isn't charged. Restricted Gmail scopes may need a yearly independent CASA security assessment, depending on Google's determination. The app currently avoids restricted scopes in its own client.

## External approvals

| Item | Status |
|---|---|
| Google verification | **Not submitted** (GOOG-041, BLOCKED: owner + Google) |
