# Audit: one shared Takion quote feed, orders on each user's own account

2026-11-28. Research only: nothing built, loaded, sent or pushed. Not legal advice. Contract text is summarised with
its section number and link; one clause is quoted, the rest is left for you to read at the source.

## The model audited
One account (JSUH) supplies bid and ask to all users; each user connects their own account; signals are executed on
each user's account at JSUH's prices; exits are managed on the user's account; everyone sees the same prices.

## Sources
| Key | Document | Where |
|---|---|---|
| T-B | Takion's "Agreement for Market Data Display Services", Exhibit B form, page dated 4 March 2013 | https://takiontrading.com/nyse-exhibit-b/ |
| T-MD | Takion list of raw feeds | https://takiontrading.com/marketdata |
| UTP-SA | UTP Plan Subscriber Agreement 2019-1 (Nasdaq-listed stocks) | https://www.ice.com/publicdocs/NASDAQ_UTP_Plan_Subscriber_Agreement.pdf |
| UTP-DP | UTP Data Policies, published October 2026 | https://www.utpplan.com/DOC/Datapolicies.pdf |
| G | Takion API Starters Guide R2 (2015), inside the SDK archive you supplied | local |
| H | SDK 1.0.8.129 headers | local |
| L | Takion logs and our probe files on the development laptop | local |

**Not found:** a Takion software licence or end-user terms (none in the install folders or on the pages read); the
words "one subscription per user" anywhere; your written approvals from Takion (not seen by me). NYSE/CTA policy
documents were not successfully read, so rules specific to NYSE-listed data rest only on T-B.

Which agreement you actually signed is not known to me. Check it against these.

## A. May one account's quotes be used to place orders on other users' accounts? -> NOT ALLOWED (on the terms found)
- T-B section 1, paragraph 5: "Subscriber shall not furnish Market Data to any other person or entity."
- T-B paragraph 16: a non-professional may use the data only personally and not for business. Paragraph 5: others
  only within their own business. Paragraph 8: the agreement cannot be assigned to someone else.
- T-B questionnaire asks whether you trade with another person's capital or for an entity: answering yes affects
  non-professional status.
- UTP-SA section 1: the subscriber may not furnish or give access to the information to any other person, office or
  place. Its definition of Information (section 16) also covers processed forms from which the data can be identified,
  so sending your bid or ask as another account's limit price is very likely covered. (Last clause is my reading.)
- A separate written licence or a vendor/distribution agreement could change this answer. None is known.

**"One subscription per user": UNKNOWN.** The phrase was not found. Related: UTP-DP (Unit of Count) forbids
simultaneous access under one user ID unless the vendor tracks and reports the sessions, and forbids sharing a limited
number of sessions among more people. Whether Takion allows two logins on one account: unknown.

## B. May exchange quotes be shown to other users? -> NOT ALLOWED as a subscriber; needs distribution licensing
- T-B paragraph 5 (quoted above).
- UTP-DP, Redistribution Policy (pages 7-8): non-professional subscribers may not redistribute. Showing data to
  outside people is "external distribution" by a vendor, who must hold the vendor agreement, qualify each subscriber,
  administer subscriber agreements, report usage and pay fees.
- UTP-DP, Non-Display Policy: use inside an electronic trading system, for oneself or for customers, is its own fee
  category; automated order generation and price referencing for algorithmic trading are listed as non-display use.
  Whether and how this applies to you or to each user: **unknown** - ask.
- NYSE-listed data (CTA): own policies **not read**; T-B still applies.

## C. Can an order on account X use account Y's market data? -> Technically LIKELY, never tested; licence says no (A)
- H: the order call belongs to the account object inside the logged-in Takion, and the limit price, bid, ask and last
  are values the caller passes in. So numbers from elsewhere can be passed. Whether the server or risk checks compare
  them with its own data: unknown. Our code has never sent an order.
- What each account needs (H, G): its own Takion running and logged in over VPN, the extension of the same API version
  loaded (G), the account present and trading allowed, execution entitlements and a route.
- Market-data rights are set per login, separately for the user and for extensions (H; L: one login showed extension
  rights 0, a later session 73727). Whether X can trade a symbol without its own data rights: unknown.

## D. Can a PC stay connected 24 hours? What about a VPS and logins? -> UNKNOWN
- G: a VPN is required; the servers disconnect after about 30 minutes with no traffic.
- L: the JSUH session on the laptop ran from 09:12 New York on 27 Nov to at least 02:18 on 28 Nov (about 17 hours),
  with six disconnect lines on the 27th. This is not proof of 24-hour operation or of what happens while asleep.
- G: an extension can be set to load automatically at login. Unattended or saved login: not documented in G or H.
- One login per account at once: **unknown**.
- If the laptop is off or asleep, nothing on it runs. A user needing continuity needs Takion on a machine that stays
  on (their own VPS), with someone able to log in again. Whether Takion permits that: ask.

## E. Can stop and target rest at the broker? How are results reported? -> UNKNOWN
- H lists order types stop and stop-limit, and three stop kinds: native, trailing and synthetic (synthetic can trigger
  on bid, ask, midpoint or last). It has an OCO grouping call, a "cancel stop orders at market close" setting and a
  "cancel on disconnect" setting. A header comment says good-till-cancel orders are kept on the client machine.
- L: a demo log shows the setting "cancel stop orders on market close" as YES.
- **None of this says that a stop rests at the broker.** Names like "synthetic" suggest some stops live in the
  application. No document found describes it.
- Reporting (H): observer messages exist for new order, order update, new execution, cancel rejected, cancel error,
  new position, updated position and position deleted. No prose documentation of their guarantees was found.
- G (2015) says API trades do not appear in the Takion application and that the API ignores manual trades. If still
  true, "close it by hand in Takion" may not work for our orders. Must be confirmed.

## F. What does TD_IsSimulation()=true mean? Can it be real money? -> UNKNOWN
- H declares the function without any description. The account object has its own simulation flag, and the headers
  list server environments production, simulation, staging and development.
- L: it returned true in the 27 Nov 14:15 UTC run, which the log places in the JSUH session. Both JSUH and the demo
  login JZZZ show "SIMULATION" risk-profile lines and "Simulation Sim" lines. No "logged to executor" line was found
  in the JSUH logs of 27-28 Nov.
- So the logs do **not** show that JSUH is a live-money account, and do not prove it is not. Your statement that it is
  real is recorded. Do not send any order until Takion and your broker confirm in writing.

## G. Can a demo account receive quotes or take orders? -> Orders: yes (manual, observed). Extension quotes: unknown
| Observation (L) | Result |
|---|---|
| Demo JZZZ, 24 Nov, six manual limit orders | each reached "on market" with a simulator reference, then cancelled. None filled |
| Demo JZZZ screen, 25 and 27 Nov | quotes visible |
| Demo JZZZ extension, 27 Nov 10:07 UTC | extension rights 0, quotes zero |
| Orders sent by an extension on demo | never attempted |
- G describes connecting with a demo account, so demo accounts exist for development.
- Reconciliation: the statement "demo gives no data and allows no trading" does not match the logs for manual orders
  and on-screen quotes. It does match our one extension-quote result. Perhaps Takion meant extension data or trading
  for client use; that is a guess. Ask.

## What this means for the model
Items 1, 3 and 5 (one shared feed pricing and shown to everyone) conflict with the subscriber terms found. The part
that avoids that conflict: **each user's own Takion data prices only that user's orders and is shown only to that
user** (how the current local build shows quotes). Automated (non-display) use and our website relaying a user's own
quotes back to them still need confirmation. Trading other people's accounts from our signals may also raise
investment-adviser or broker rules: not researched; ask a lawyer.

## Questions to send (exact wording)

To Takion:

> 1. Please send the licence or terms of use that apply to the Takion software, its API, and the market data on our account, including any user, device or session limits.
> 2. May bid and ask received on one account be used to price or trigger orders on a different customer's account? If any form is allowed, which agreement and fees are required?
> 3. May those quotes be displayed to other customers on our website? Are we then a market data vendor or redistributor, and which exchange agreements must be signed first?
> 4. Does automated order generation by an extension count as non-display use for us or for each customer? Who declares and pays it?
> 5. May each customer's own quotes be relayed through our server and shown back only to that customer?
> 6. Is "one subscription per user" a rule on our accounts? Please give its exact text. May one account be logged in twice at the same time?
> 7. Is unattended login and automatic reconnection supported, including on a Windows server? What are the VPN idle timeout and daily restart times?
> 8. For orders sent from an extension: can a stop and a target rest at your server or the broker and stay active if Takion or the PC is off? Please describe native, synthetic and OCO behaviour per route, including pre-market and after-hours.
> 9. How should an extension confirm fills, partial fills, rejections, cancels and position closes? Do extension orders appear in the Takion window and can they be closed there by hand?
> 10. What exactly does TD_IsSimulation() report? Is account JSUH a live-money account? If so, why does it return true and why does the log show "CustomRiskProfile SIMULATION JSUH"? What should an extension check before treating orders as real?
> 11. What can a demo account do: on-screen quotes, extension quotes, manual orders, extension orders?
> 12. Please confirm in writing that your approval for extension and connector trading covers other customers' own accounts, and state any conditions.

To your broker:

> Is account JSUH a live-money account? Which market data agreements did I sign for it, am I classified as professional or non-professional, and may I use the data for automated trading?

## Steps for you
1. Collect what you already have: the agreements you signed for JSUH and Takion's written approvals. Compare them with this page.
2. Send the broker question first; it decides whether JSUH is live and your data classification.
3. Email Takion the 12 questions as one message and ask for written answers naming the documents.
4. If Takion says sharing is possible, ask for the vendor agreement and fees, and have a lawyer read them, including the advice and copy-trading question.
5. Send me the written answers. Until questions 2, 3, 8, 9, 10 and 12 are answered, no build of the shared-feed model and no live order.
