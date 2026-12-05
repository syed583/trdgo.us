# FINAL DRAFT - not sent

**Subject:** Extension market data entitlements for logins JZZZ and JSUH, and SDK order questions

Hello Takion Support,

Thank you for your written confirmations. We are writing about extension market data and a few points we could not settle from our own logs and the SDK headers.

Our reading, which we would like you to confirm or correct, is that extension access is set per login on your servers: one setting for whether extensions are allowed, and a separate extension market-data mask. If a DLL registration is also needed, please tell us.

On 27 November 2026 we saw the following in Takion's own log. For login JZZZ the line reads "LOGGED to MarketData JZZZ 0 |MDServer 1.143.665.109| 192 0 0 2". Our extension (TakionBridge.dll) read userL1=YES, extensionL1=NO, extensionPrint=NO, mdEntitlements=192 and extEntitlements=0, with status NOT_ENTITLED_FOR_EXTENSIONS. The "Ext No Entitlements" list on that log line names every feed, including UQDF and UTDF. For login JSUH the line reads "LOGGED to MarketData JSUH 0 |MDServer 1.143.665.98| 73727 0 0 10". Our read-only extension (TakionQuoteProbe.dll), loaded in the JSUH session, read userL1, extensionL1 and extensionPrint as YES, with mdEntitlements and extEntitlements both 73727, and live quotes arrived.

We read the first number on each line as the user market-data mask, and the second as the logon flags field printed in hex. The extension mask is not printed on that line; we took it from TD_GetExtMarketDataEntitlements() and from the "Ext No Entitlements" list.

Our requests:

1. Please confirm whether the extension-enable setting is on for each of the logins JZZZ and JSUH. Our logs show nothing that disables extensions on either login, and an extension did load on JSUH.
2. JZZZ's extension mask is 0, so it needs extension market-data entitlements. Please set them for the stock feeds: Level 1, Level 2 depth, and trades (Time & Sales / prints), matching the user entitlements.
3. For JZZZ, please also widen the user market-data entitlements, which are now only UQDF and UTDF (mask 192).
4. On JSUH, the log shows a "Simulation" clearing-firm line at start-up, and TD_IsSimulation() returned true. Our logs of 27 November contain no ENV=Production line for either login. What sets this flag, and what is the recommended way for an extension to tell a live session from a simulated one?
5. What do the third and fourth numbers in the "LOGGED to MarketData" line mean (for example "0 2" for JZZZ and "0 10" for JSUH)?
6. Please confirm that no per-DLL registration, hash or signature approval is needed, including after rebuilds. If any is needed, please tell us what to send. For reference, the SHA-256 of TakionBridge.dll is c9bf9e647376461219def2731bda6670c6360b79074765dacf8b64aea04d9b28. Our two read-only extensions are TakionQuoteProbe.dll and TakionMonitor.dll.
7. Please describe, with an official C++ example, how an extension places server-side stop, target, bracket and OCO orders, reduce-only exits, and several independent trades in one symbol, and how partial fills and manual changes are reported.
8. Please provide a simulation account with SDK permissions equivalent to our live account, including extension market data.

Thank you.

Kind regards,
[Your name]
[Company]
[Takion customer reference]
