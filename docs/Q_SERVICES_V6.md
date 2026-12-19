# LEMMIQ 6.0.0 • Q Services

## Public release

Every new service starts **off**. In the PWA, go to **More → Q Services** or **Q Economy → Q Services**. A public preview is available at [Q Services](https://app.lemmiq.com/web/life/index.html). The public catalogue exposes availability and the enabled partner name. Disabled entries explain the service without collecting data or offering a transaction. Server routes enforce availability independently of the UI.

| Area | Included in this release | Before opening |
|---|---|---|
| Q Travel | Trip planner with saved budgets and daily itinerary, optional AI ideas, flights, hotels, events, rides and eSIM | Planner has its own switch. Remaining services need approved partners. |
| Everyday | Recharge, bills, shopping, digital gift cards and deals | Each needs its own hosted partner integration. |
| Q Exchange | Redeem confirmed partner reward Q and request payout of separate cleared AUD earnings | Verify the partner’s settlement contract, authorisation and eligibility checks. Set per-member daily limits. |
| Q Card | Virtual and physical card application handoff and application status | Contract with an issuer, complete scheme and operational approvals, integrate hosted verification and test status notifications. |

No card programme is connected. There is no Visa or Mastercard endorsement, card funding, custody, exchange trading, guaranteed conversion or Q-to-USDT market in this release. Card or payout approval must come from an authorised provider. The issuer controls card details, verification, balances, fees and delivery. Do not collect identity documents, bank credentials or card numbers in LEMMIQ chat or admin notes.

## Open a service

1. Sign in with a **Master Admin** account. Use **More → Q Services → Admin** or **Q Admin → Settings & Security → Q Vault & AI pricing → V6 · Q Services settings and reports**. The direct [admin link](https://app.lemmiq.com/web/life/index.html#admin) requires an existing authorised session.
2. For the trip planner, review the data policy and AI spend before enabling. Plans are stored server-side for that member. No personal documents are required. The optional suggestion sends destination, duration, group size, trip style and total budget to the existing AI service only after explicit confirmation and the Q Shield AI setting. The member is charged no Q. Provider costs may apply to LEMMIQ.
3. For a partner service, obtain the relevant agreement and approvals. Have the technical team connect and test that provider on an isolated environment. Put credentials into host secrets. Service switches do not create partner accounts. Never add secrets to source code or the audit log.
4. After testing, deploy the approved configuration with switches still off. Check the exact provider in Admin. For Q Exchange or payout, first save a positive daily limit with the service disabled. The reward rate and both limits default to zero. Limits are per member per UTC day. A$100 in eligible spend earns the configured number of whole Q, rounded down per confirmed order.
5. Turn on just that service, enter an audit reason, review the changes and confirm. Check the directory in a separate account. A stale revision is rejected. Turning a service off blocks new requests. Turn off its switch before changing or removing any integration. Previously issued links must also be invalidated by the provider if needed.
6. Existing itineraries can still be read and deleted. Existing receipts remain visible. Signed final events are accepted for outstanding orders while public switches are off. Retain callback keys until reconciliation finishes.

## Partner configuration

The operator controls the comma-separated server variable Q6_APPROVED. Leave it unset until documentation and production readiness are verified. Only include the exact keys listed below. An approval flag alone cannot open any service. The admin switch, configured connector and applicable limits are also checked. The server checks presence and format. It cannot verify contracts or working credentials automatically.

| Keys | Configuration |
|---|---|
| planner | Local planning. Optional existing ANTHROPIC_API_KEY for AI suggestions. |
| flights, hotels | Q6_DUFFEL_TOKEN for [Duffel Links](https://duffel.com/docs/guides/duffel-links) or a signed partner adapter. Each action opens a fresh partner-hosted search in AUD. The built-in connector records only that a link was created. Booking confirmation, cancellations, fulfilment and refunds remain with Duffel. No Q is earned from a redirect. |
| tickets | Q6_TICKETMASTER_KEY for [Ticketmaster Discovery](https://developer.ticketmaster.com/products-and-docs/apis/discovery-api/v2/) or a signed adapter. The search lists Australian events and links to Ticketmaster for purchase. |
| rides, esim, recharge, bills, shopping, giftcards, deals | A signed partner adapter for each service. |
| exchange, payout, virtual, physical | Signed adapters with partner-managed onboarding, jurisdiction and eligibility checks. Confirm available funds, final fees and explicit customer authorisation at the provider before execution. |

The generic connector requires a provider-specific implementation of the contract below. No external issuer, payout, mobile, commerce or utility account is bundled. The hosted methods are handoffs. They are not direct payment or fulfilment engines. Test the actual provider implementation before launch.

### Adapter contract

For each service K in uppercase, supply Q6_K_PROVIDER (display name), Q6_K_API (HTTPS adapter endpoint without a query), Q6_K_HOST (one exact HTTPS checkout hostname) and Q6_K_SECRET (a unique high-entropy shared secret of at least 32 characters). Replace K with the key, for example Q6_VIRTUAL_HOST. The signed connector takes priority over the built-in connector. Use a different key per service and environment. Do not change the provider, endpoints or keys while sessions or refunds remain open.

LEMMIQ sends a POST containing action (open or refund), service, opaque reference, pseudonymous subject, units, unit and return_url. The subject is derived from the user ID using the service secret. Protect it as customer data. The adapter must bind each short-lived session to the intended verified customer. It must deduplicate on Idempotency-Key, enforce its own limits and reject a reused or invalid signature. Opening a session must never itself transfer funds or issue a card. An open response contains reference and url. A refund acknowledgement contains reference and accepted true. Hosted return navigation is never proof of success.

For both directions X-Q-Time contains Unix seconds, X-Q-Signature contains the lowercase hexadecimal HMAC-SHA256 of the timestamp, a single period and the exact UTF-8 JSON bytes. Callbacks are accepted within five minutes. Verify native partner events independently in the adapter before signing. Send signed callbacks to POST /v6/events/{service}. Do not forward raw identity, card or bank data. Retries reuse the same event and body with a fresh timestamp and signature.

| Field | Meaning |
|---|---|
| event | Unique event identifier, 6–120 safe ASCII characters |
| reference | The original 32-character hex reference |
| receipt | Stable provider receipt identifier, unique across the provider’s services |
| state | completed, failed or cancelled for orders. approved, rejected, failed or cancelled for card applications. refunded or refund_declined for full refund outcomes. |
| currency | AUD |
| amount_cents | Gross confirmed sale in cents, or payout cents for a successful payout. Zero for cards, Q redemption and failed orders. |
| earnings_cents | Cleared AUD earnings verified and funded by an authorised partner. Zero unless explicitly allowed via Q6_EARNINGS_SOURCES, a comma-separated list of approved sale sources. |
| units | Whole reward Q for a redemption or cents of AUD earnings for a payout. Zero otherwise. |

Only signed completed eligible purchases can contribute partner benefits. Stored order rates are fixed at request time. Spending reserves only the separate V6 benefits ledger. Failed and cancelled requests release holds once. The app keeps uncertain requests pending, including a timeout. Review them with the provider by reference. Have the adapter send or retry the verified final event. Avoid resubmitting or releasing funds based on a customer screenshot. The provider must send a cancellation event for abandoned and expired sessions.

Admin reports list 50 receipts per page. Request a full refund for a supported settled transaction with a reason. A request alone makes no ledger adjustment. The provider must confirm the original amounts and receipt. Refunds reverse earned rewards and earnings or restore redeemed Q. A reversal after spend may produce a negative partner balance, which prevents overspending. Reconcile disputes and partial refunds with the provider before wider release. Completed payouts and card applications cannot be reversed through this tool. The settings log displays the 30 most recent changes. The server keeps the complete audit history.

## Operations

Six new tables are created additively on startup with the life6_ prefix. Existing Q Economy, Q Vault, Q Shield and Q Predict tables are unchanged. The default Q Vault fee remains 2 Q per extra encrypted backup for 30 days unless previously edited. No partner credentials or production data are part of the source bundle.

Check GET /health for version 6.0.0 and GET /v6/catalogue for 15 disabled services before the first activation. To pause, turn off the affected switch and reconcile pending orders. To roll back the public shell, preserve the database and keep the callback receiver available while outstanding transactions settle. Avoid dropping the new ledger or audit tables.

Validation covered SQLite and PostgreSQL, simulated provider events and API responses, Chromium on mobile and desktop widths, the V5.0.2 migration and a separate Android beta build. Actual bookings, production webhook delivery, issuer verification, cash payouts, device-level Android operation and partner acceptance testing are outstanding.
