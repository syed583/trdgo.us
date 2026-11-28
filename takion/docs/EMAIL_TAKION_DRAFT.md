# DRAFT - not sent

**Subject:** Extension registration and market data authorization: TakionBridge.dll (SDK 1.0.8.129, x64)

Hello Takion Support,

Thank you for your written confirmations. As requested, here are the identification details of our extension.

**Extension to register**

- File name: TakionBridge.dll
- Extension product name: TakionBridge
- Extension version (reported by GetExtensionVersion): 1.0.0.0, release build
- Windows file version and product version: not set in the file
- SHA-256: c9bf9e647376461219def2731bda6670c6360b79074765dacf8b64aea04d9b28
- MD5: 6a6b7d950eb9e233f3337d34de7397b1
- Size: 326,144 bytes
- Build time: 2026-11-27 10:03:47 UTC (file and PE header; the extension's build-date export returns 0)
- Architecture: x64
- Digital signature: none (unsigned)
- Unique extension identifier: none beyond the name; it returns the SDK constant validExtensionCode (1)
- Registration key: we do not have one
- Built against: Takion SDK 1.0.8.129 (TakionData headers 1.0.8.127, TakionUtils 1.0.8.128), loaded in Takion
  1.0.8.129 x64

This DLL contains order-submission code for a limited test and is currently disarmed.

We also have two separate extensions that only read data and contain no order submission. Please register them too:

| File | Size (bytes) | Build time (UTC) | SHA-256 |
|---|---|---|---|
| TakionQuoteProbe.dll | 134,656 | 2026-11-27 10:15:19 | 60a99bf009db5e6d4bcda53cca487a83b001199d931c40121e047f6f771e372b |
| TakionMonitor.dll | 144,896 | 2026-11-28 07:44:34 | d3bdde59c7fead96cc781ad480cca120040973ad44ae645605ad96dc443df41e |

**What we observed on 27 November 2026**

- User JZZZ (demo), 10:07 UTC, TakionBridge.dll: userL1=YES, extensionL1=NO, extensionPrint=NO,
  mdEntitlements=192, extEntitlements=0, status NOT_ENTITLED_FOR_EXTENSIONS.
- Account JSUH, 14:15 UTC, TakionQuoteProbe.dll: userL1, extensionL1 and extensionPrint all YES,
  mdEntitlements=73727, extEntitlements=73727, live quotes received.

Could you explain the difference and confirm which permissions each of the two now holds?

**Our requests**

1. Register and whitelist the DLLs above.
2. Authorize extension-level Level 1 and Level 2 market data.
3. Grant Time & Sales and trade-print permissions to the extensions.
4. Tell us whether each rebuild of a DLL needs a new hash approval.
5. Tell us whether whitelisting can use a permanent extension identifier or our digital signature instead of each
   DLL hash, and how to obtain or register it.
6. Send the compatible SDK documentation and official C++ sample projects, in particular for: server-side stop,
   target, bracket and OCO orders; reduce-only exits; multiple independent trades in one symbol; partial fills; and
   the callbacks for order status and manual changes.
7. Provide a simulation account with SDK permissions equivalent to our live account, including extension market data.
8. On account JSUH, TD_IsSimulation() returned true and the Takion log shows "CustomRiskProfile SIMULATION JSUH",
   while you have confirmed that JSUH is a live account. Please explain these two indicators.

Thank you.

Kind regards,
[Your name]
[Company]
[Takion user / customer reference]
