# DRAFT v2 (2026-12-04) - not sent

**Subject:** Please enable extensions and extension market data for logins JZZZ and JSUH

Hello Takion Support,

Thank you for your written confirmations. From our logs and the SDK headers we understand that extension access is
set per login on your servers (extensions on or off, and a separate extension market-data mask). Please correct us
if a DLL registration is also needed.

**What we see (27 November 2026, from Takion's own logs)**

- JZZZ: `LOGGED to MarketData ... 192 0 0 2`. Our extension read userL1=YES, extensionL1=NO, extensionPrint=NO,
  mdEntitlements=192, extEntitlements=0 (NOT_ENTITLED_FOR_EXTENSIONS).
- JSUH: `LOGGED to MarketData ... 73727 0 0 10`. Our read-only extension read userL1, extensionL1 and extensionPrint
  all YES, mdEntitlements=73727, extEntitlements=73727.

**Requests**

1. Please enable extensions for logins JZZZ and JSUH, and confirm the setting for each.
2. Please set the extension market-data entitlements for both logins to the stock feeds: Level 1, Level 2 depth,
   and trades (Time & Sales / prints), matching the user entitlements.
3. For JZZZ, please also widen the user market-data entitlements (now only UQDF and UTDF, mask 192).
4. On JSUH, TD_IsSimulation() returned true and the log shows "CustomRiskProfile SIMULATION JSUH". What sets this
   flag, and what is the recommended way for an extension to tell a live session from a simulated one?
5. What is bit 0x10000 in the JSUH mask (73727 = 0x11FFF)?
6. Please explain the last two numbers in the `LOGGED to MarketData` line (for example `0 2` and `0 10`).
7. Please confirm no per-DLL registration, hash or signature approval is needed, including after rebuilds. If any is
   needed, please tell us what to send. Our files, for reference: TakionBridge.dll (SHA-256
   c9bf9e647376461219def2731bda6670c6360b79074765dacf8b64aea04d9b28), TakionQuoteProbe.dll, TakionMonitor.dll.
8. Please describe, with an official C++ example, how an extension places server-side stop, target, bracket and OCO
   orders, reduce-only exits, several independent trades in one symbol, and how partial fills and manual changes
   are reported.
9. Please provide a simulation account with SDK permissions equivalent to our live account, including extension
   market data.

Thank you.

Kind regards,
[Your name]
[Company]
[Takion customer reference]
