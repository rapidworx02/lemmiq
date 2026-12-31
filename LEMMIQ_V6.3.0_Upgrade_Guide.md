# LEMMIQ V6.3.0 — Unified Experience
**Release candidate · 31 December 2026 · Based on V6.2.1**

## 1. Release contents
- `LEMMIQ_V6.3.0_Next_Build_Patch.zip`: recommended overlay for the existing GitHub checkout at the audited V6.2.1 baseline. Extract the contents into the repository root; review Git diff before committing. This is an overlay, not a clean replacement.
- `LEMMIQ_V6.3.0_Source.zip`: full recovered source tree with V6.3.0 edits, for development/reference.
- `LEMMIQ_V6.3.0_Android_Beta.apk`: separately installable public-beta build (package `com.lemmiq.app.lifebeta`, version `6.3.0-beta`, versionCode 124, Android debug certificate). Not signed with your production release key.
- `LEMMIQ_V6.3.0_Test_Report.txt`: test outcomes, limitations and staging checklist.

The audited live source baseline was GitHub commit `6b86d708af8266dfce68a21e8e531397b5fdf826` (V6.2.1). The source was reconstructed from an earlier delivered source archive and the GitHub comparison; each of the 49 current changed non-generated files was checked against its Git blob hash. Published APK/generated binaries were not reconstructed. The archive includes older historical documents; this guide takes precedence over those.

## 2. Changes

| Area | V6.3.0 implementation |
|---|---|
| Navigation | Web primary navigation is Chats, Q Economy, Q Earning, Calls, More. Creators remains reachable from Chats and More. Existing programmatic route remains functional. Native selection stays on Chats while using Creators. |
| Chats | Four destination buttons wrap safely, search and quick-action layout adjusted, wider desktop conversation column, focus-visible and mobile navigation labels. Existing conversation, AI and call actions remain intact. |
| Group information | Larger group photo, four responsive setting destinations, consistent actions. Existing group photo/media/member handling retained. No new disappearing-message or chat-lock protocol. |
| Q | One normal web text input is shared by existing standard Ask Q and context-aware Ask with insights actions. Context-aware quick prompts and previous thread answers are retained, as are Vision, camera and voice input in the standard flow. Backend endpoints and permission gates remain distinct. |
| Q Meetings | Explicit instant/scheduled creation, cap-based participant-minute preview and activation/usage budget estimate, existing host-funded hold flow, server-reported live budget meter, existing threshold notices, host-only end receipt with held/charged/released Q and participant-minutes. Pre-join mic/camera-off guidance; no new media provider or metering algorithm. |
| Q Economy | Responsive wallet tabs, improved readability, partner-exchange preview distinguished from Q Earning's Q Exchange. Existing wallet balances, packages, transfer, refer and activity rules unchanged. |
| Q Earning | Demo vs real wallet access retained; balanced wallet counters and wrap category chips; prediction locks explicitly labeled separately from pool allocations. Existing pool page remains the source of pool balances. No combined total derived from potentially incomplete pool history. |
| Business Packages | Discover, My businesses (followed/owned approved listings), Applications. Existing follow/contact, business reports and admin approval flows preserved, with no purchases or financial ledger. Native directory mirrors these sections. |
| Creators | No duplicate primary destination; explicit personal-chats/discovery links from the professional inbox, existing paid creator flows retained. |
| Calls & Updates | Web/native All, Missed, Voice and Video filters; existing redial, contact selection and meeting link. Web status empty-state and creation-action treatment improved. |
| More | Organized Account, Q tools, Business & activity, Support & app sections on web; grouped native More menu, clearer notification status. Existing role-gated admin card remains hidden when unauthorized. |
| Admin | Desktop dedicated wider workspace with return-to-More button; existing admin section navigation grouped into Workspace, Finance & markets, Operations, with text search by section label/description. Mobile categorized dropdown. Same gated sections, request centre, controls, permissions and audit logs. |
| Q Shield / Q Services | Version label refreshed, partner exchange described separately from the actual Q Earning Exchange. |
| Accessibility / cache | Improved focus, consistent hit areas, wrap/overflow and reduced motion. PWA cache `lemmiq-630-r1`; current edited web assets cache-busted. |

## 3. Financial and privacy boundaries
No new treasury, Q issuance, withdrawal, exchange, payment provider, accrual, pool, rank, referral or meeting billing algorithms. No activation switches were changed. Q Economy and Q Earning continue to be separate. Business directory owners cannot take customers' funds through Lemmiq; custom business payment plans and I-Boost integrations are not included. Do not treat independent directory listings as endorsed investments. Existing eligibility and permissions remain in force.

**Meeting example:** with the current example rates 10 Q activation + 1 Q per participant-minute, 150 participant-minutes costs an estimated 160 Q. A 150 Q hold leaves 140 Q for usage (approximately 140 participant-minutes at that rate). Rates come from existing configuration; actual charges and released amounts come from the server. Budget must exceed the activation cost. The host starts the room after creating it; scheduling itself does not charge Q.

## 4. Recommended deployment (review first)
1. Save a database backup and existing Render/environment configuration, including current feature flags. Save the production APK and signing keys separately. Do not copy secrets into the source archive.
2. On your development PC, open your existing Lemmiq repository and run:
   ```text
   git status
   git checkout main
   git pull --ff-only
   git rev-parse HEAD
   git checkout -b lemmiq-v6.3.0-unified
   ```
   If your checkout is newer than the audited commit, review/merge each overlapping file instead of overwriting.
3. Extract **Next_Build_Patch.zip** into the repository root (not inside another nested directory). On Windows PowerShell, using the actual download path:
   ```powershell
   Expand-Archive -Path "$HOME\Downloads\LEMMIQ_V6.3.0_Next_Build_Patch.zip" -DestinationPath . -Force
   git status
   git diff --check
   git diff
   ```
   Keep your existing environment, database, provider secrets, uploaded media and `backend/web/downloads/LEMMIQ.apk`. Do not delete files merely because they are not supplied in the overlay. The beta APK is not the production download.
4. Run the offline UI-contract check:
   ```text
   node qa/ui630_test.cjs
   ```
   Run backend tests in your normal test environment, never against production DB. The local test run used an isolated SQLite database, mocked meeting provider and scheduler isolation.
5. Create a commit and push the branch only when you are satisfied:
   ```text
   git add VERSION.txt backend android/app qa/ui630_test.cjs LEMMIQ_V6.3.0_Upgrade_Guide.md LEMMIQ_V6.3.0_Test_Report.txt
   git commit -m "LEMMIQ V6.3.0 Unified Experience"
   git push -u origin lemmiq-v6.3.0-unified
   ```
6. Deploy the branch to a separate staging service with a separate database and no live funds. Verify the exact checklist below. Only then merge to the Render deployment branch and deploy using your existing workflow. Confirm the health endpoint reports `6.3.0`, sign in and refresh/close-reopen the installed PWA so the new service worker activates. Do not clear all browser data unnecessarily.
7. Install the beta APK on a test Android device (not as a substitute for your production-signed build). It uses the configured API base URL; the existing default in source is app.lemmiq.com, so use only harmless test-account actions on that service. The built APK is debug-signed, uses a separate application ID and is not a Play production AAB. To publish, build and sign the proper production variant with your original keys and correct application ID after staging QA.
8. If any critical issue occurs, revert the release commit and deploy the last known-good version. No schema migration is introduced by this release. Do not restore a stale database snapshot unless following your data-recovery procedure.

## 5. Staging acceptance checklist
- Web at 360px, 390px, 768px, 1024px and wide desktop; both themes. Navigation stays usable, no horizontal page overflow, creator and individual chat actions reachable.
- Direct/group conversations: avatar upload and reload, message compose, group member role gates, group media, call buttons, unread/active state, Q quick prompts and standard/insights questions (including camera + voice).
- Meetings: instant/scheduled form, passcode and waiting room, disabled switch, 150 Q planning example, start with test budget, live meter, existing warning thresholds, end/unused release and receipt. Reconcile against the test ledger. Test audio/video permissions and screen-awake behavior on two devices.
- Q Economy and Q Earning: compare before/after test balances, access verification, package/transfer/withdrawal restrictions, demo separation, existing pool allocations, partner-exchange preview vs actual Q Exchange.
- Business directory: feature off/on, empty, approved, followed, owned, pending and rejected listings; submit a test application, admin review and update report, contact existing approved business.
- Creator discovery, professional inbox and creator application/approval; status empty/new/viewed; call history filters; profile, networker, More notification management, official support and Android link.
- Admin: master vs support vs ordinary user, section search/group navigation, menu return, financial requests and permissions unchanged. Check denial of unauthorized existing API actions.
- Native: install separate beta, login test account, navigate all five destinations and grouped More, switch call filters and Business tabs; meeting WebView shows updated server UI only after web deployment.
- Verify existing voice note workflow with current API on real devices. Legacy test `/v23/chats/{id}/voice` returned 404 on both audited baseline and candidate.

## 6. Remaining before production approval
No visual browser render of the modified app was possible in the build executor (Chromium socket creation was denied), and there was no physical-device, real media or live money test. This is a release candidate, not a deployed or production-certified release. Defer full pre-join hardware preview, new privacy protocol, deeper Q assistant backend consolidation, total cross-feature wallet aggregation, business-owner/staff dashboards, company-specific packages, and I-Boost financial integration to separate scoped releases. Native UI changes cover the listed screens; the complete web design refresh is not a native screen-by-screen redesign.
