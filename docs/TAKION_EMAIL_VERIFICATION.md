# Takion email draft v2: verification (2026-12-05, read-only)

Checked: `takion/docs/EMAIL_TAKION_DRAFT.md` (v2, commit b84f1bec) against the Takion logs in
`C:\Users\initi\Downloads\Takion2015_1_0_8_129_x64\`, the SDK headers in `takion/sdk/Api/`, our source and the
DLLs on disk. No DLL was loaded or rebuilt, no order, nothing sent or pushed. The email was not edited.

## Step 1. The two quoted lines (verbatim, start of line; the rest of each line is shown in step 3)

- `Takion_JZZZ_112726.log:20463`
  `11-27-26 04:21:08-664 LOGGED to MarketData JZZZ 0 |MDServer 1.143.665.109| 192 0 0 2 Compress=Full MdVersion=MDServer 1.143.665.109 MdVerNum=1.143.665.109| MdPreMarketInitialize PreMarketInitialize MD No Entitlements: NSDQ ARCA BATS BATY EDGA EDGX CQS CTS NYSE AMEX OPRA XCME OTCB OTC2 BLUE  Ext No Entitlements: NSDQ ARCA BATS BATY EDGA EDGX UQDF UTDF CQS CTS NYSE AMEX OPRA XCME OTCB OTC2 BLUE`
- `Takion_JSUH_112726.log:16476` (same line again at `:67232`, 09:13:39)
  `11-27-26 09:13:02-417 LOGGED to MarketData JSUH 0 |MDServer 1.143.665.98| 73727 0 0 10 Compress=Full MdVersion=MDServer 1.143.665.98 MdVerNum=1.143.665.98| MdPreMarketInitialize PreMarketInitialize MD No Entitlements: XCME OTCB OTC2  Ext No Entitlements: XCME OTCB OTC2`

Times are New York (JSUH 09:13:02 ET = 14:13 UTC; JZZZ 04:21:08 ET).

Field order after the server name (`... |MDServer x| A B C D`):

| Field | JZZZ | JSUH | Identification | Result |
|---|---|---|---|---|
| A | 192 | 73727 | User market-data mask. Matches the "MD No Entitlements" list on each line (see step 3) | CONFIRMED |
| B | 0 | 0 | Almost certainly the logon `flags`, printed in hex. Evidence: `TMsgMdLogonResponse` has `m_flags` as its first data field, with `DISABLE_EXTENSIONS = 0x10000000`, `SUBSCRIPTION_ONLY = 0x40000000` (`TakionDataApi.h:12294-12299`). The print format itself is not in any header, so this is an inference | LIKELY, not proven |
| C | 0 | 0 | UNKNOWN (unnamed in SDK headers; searched `TakionDataApi.h:12258-12320`, `TakionGui.h`, `TakionUtilsApi.h`) | UNKNOWN |
| D | 2 | 10 | UNKNOWN (same search). The message also has `reserved`, `compression`, `requestId`, `userType`, but the log does not say which is printed, and `Compress=Full` is printed separately | UNKNOWN |

**The extension mask is not a number on these lines.** The email says "0" is the extension mask; that is not what
the line shows. The extension mask is established elsewhere: JZZZ's "Ext No Entitlements" list names every feed
including UQDF and UTDF (all 17), which is mask 0; JSUH's lists only XCME OTCB OTC2. Our own probe printed
`TD_GetExtMarketDataEntitlements()` (`Bridge.cpp:156`, `QuoteProbe.cpp:78`): 0 for JZZZ and 73727 for JSUH
(`takion/docs/PROGRESS.md:8-11, 33-34`).

## Step 2. The last two numbers
- B (`0`, `0`): flags with no bit set. If B is the flags field, then DisableExtensions (`0x10000000`) was NOT set
  for JZZZ or JSUH on 27 Nov, so JZZZ's lack of extension data came from its extension mask (0), not from that bit.
  This is not proven, because the field is unnamed.
- C and D: UNKNOWN. Do not assign a meaning.
- The third-party analysis pasted on 2026-12-04 decodes JTAS's second number (50000000 to 40000000) as exactly the
  `0x10000000` bit. That matches the header enum above, but those JTAS lines are not in our logs.

## Step 3. Bit 0x10000 in 73727
- 73727 = 0x11FFF (arithmetic checked: 0x11FFF = 73727, remainder 0).
- The enum in `TakionDataApi.h:12242-12256` lists bits 0x001 to 0x800 and is **commented out** (`/* ... */`).
- The live enum is `TakionUtilsApi.h:541-562` (`enum MdEntitlements : unsigned char`), used as `1 << index`:
  NSDQ 0, ARCA 1, BATS 2, BATY 3, EDGA 4, EDGX 5, UQDF 6, UTDF 7, CQS 8, CTS 9, NYSE 10, AMEX 11,
  **OPRA 12 (0x1000), GLBX 13 (0x2000), OTCB 14 (0x4000), OTCB_L2 15 (0x8000), BLUE 16 (0x10000)**.
  The log names GLBX as "XCME" (`TakionUtilsApi.h:323`) and OTCB_L2 as "OTC2" (assumed from the log text).
- So 0x10000 is **MDE_BLUE**, and 73727 = the 12 stock feeds + OPRA + BLUE. It lacks exactly XCME, OTCB and OTC2,
  which is exactly the "No Entitlements: XCME OTCB OTC2" text on the JSUH line. CONFIRMED by two independent sources.
- Other hits for `0x10000` in the SDK (`FLAGS_TCPNoDelay`, a 0x10000-entry array in `TakionGui.h:2990`) are
  unrelated.
- JZZZ's 192 = 0x0C0 = UQDF + UTDF only, and its "MD No Entitlements" line omits exactly those two. CONFIRMED.

## Step 4/5. Every claim in the email

| # | Claim in email | Source checked | Result |
|---|---|---|---|
| 1 | JZZZ line `192 0 0 2` on 27 Nov | JZZZ log line 20463 | CONFIRMED |
| 2 | JSUH line `73727 0 0 10` on 27 Nov | JSUH log lines 16476, 67232 | CONFIRMED |
| 3 | JZZZ: userL1=YES, extensionL1=NO, extensionPrint=NO, md=192, ext=0, NOT_ENTITLED_FOR_EXTENSIONS | `takion/docs/PROGRESS.md:33-34`; `Bridge.cpp:156`; JZZZ log ext list | CONFIRMED (the bridge DLL's own output, recorded in our notes; raw output file not re-read) |
| 4 | JSUH: userL1, extensionL1, extensionPrint all YES; md = ext = 73727; live quotes | `PROGRESS.md:8-11`; probe load line in JSUH log `:67282` (09:15:21 ET = 14:15:21 UTC) | CONFIRMED that the probe ran in the JSUH session; the 73727/73727 read matches the JSUH logon line |
| 5 | The email says the JSUH reading was from "our read-only extension" | probe DLL is market-data only | CONFIRMED |
| 6 | "mask 192 = only UQDF and UTDF" | arithmetic + log MD list | CONFIRMED |
| 7 | "73727 = 0x11FFF" | arithmetic | CONFIRMED |
| 8 | "What is bit 0x10000?" | `TakionUtilsApi.h:541-562` | ANSWERED: MDE_BLUE |
| 9 | "Last two numbers (`0 2`, `0 10`)" | headers, logs | UNKNOWN (still a valid question for Takion) |
| 10 | `TD_IsSimulation()` true on JSUH; log shows `CustomRiskProfile SIMULATION JSUH` | `takion/docs/DECISIONS.md` (28 Nov); JSUH log shows `ClearingFirm ... Simulation` at 09:12:55 (`:65-66`) | PARTLY: the "CustomRiskProfile SIMULATION JSUH" text and the TD_IsSimulation result are taken from our notes, not re-grepped here. The Simulation clearing-firm line is CONFIRMED |
| 11 | Reference hashes: TakionBridge.dll `c9bf9e64...9b28` | recomputed from disk | CONFIRMED |
| 12 | TakionQuoteProbe.dll, TakionMonitor.dll named (no hashes in v2) | files exist; SHA-256 `60a99bf9...372b` (134,656 bytes) and `d3bdde59...df41e` (144,896 bytes); see the table below | CONFIRMED (names) |

DLL hashes recomputed from disk now:

| File | Bytes | SHA-256 |
|---|---|---|
| takion/dll_bridge/bin/TakionBridge.dll | 326,144 | c9bf9e647376461219def2731bda6670c6360b79074765dacf8b64aea04d9b28 (matches the email) |
| takion/quote_probe/bin/TakionQuoteProbe.dll | 134,656 | 60a99bf009db5e6d4bcda53cca487a83b001199d931c40121e047f6f771e372b (matches draft v1 and notes) |
| takion/monitor/bin/TakionMonitor.dll | 144,896 | d3bdde59c7fead96cc781ad480cca120040973ad44ae645605ad96dc443df41e (matches draft v1; the 28 Nov DECISIONS entry `987b730b...` is an older build) |

No hash mismatch.

## Corrections the email needs before sending
1. Request 5 (bit 0x10000): remove or reword. It is BLUE in the SDK's own enum (`TakionUtilsApi.h`), so it needs no
   answer from Takion. If kept, ask only whether BLUE is intended for JSUH.
2. Request 1 ("enable extensions for JZZZ and JSUH"): our logs do not show extensions disabled for either login on
   27 Nov (field B is 0 on both, and the probe loaded in JSUH). JSUH already ran an extension. Reword to say what we
   actually observed: JZZZ's extension mask is 0, so JZZZ needs extension entitlements; ask Takion to confirm whether
   the extension-enable setting is on for each login.
3. Request 6: say that the second number is probably the flags field (printed in hex), and ask only about the third
   and fourth numbers. Do not state field meanings that Takion has not given.
4. The statement that "0" in the line is the extension mask should not be made. The extension mask is not printed
   in that line; it was read from `TD_GetExtMarketDataEntitlements()` and the "Ext No Entitlements" list.
5. The email says "we understand extension access is set per login". That comes from a third-party explanation and
   our own readings (same DLL class, different masks on different logins); it is not confirmed by Takion. Keep the
   "please correct us" wording.
6. Request 4 (simulation markers): only the clearing-firm line "Simulation" was re-found here, and our logs contain
   no `ENV=Production` line on 27 Nov for either login. Say that, rather than implying the log shows a live state.
7. `takion/docs/PROGRESS.md` still carries the old header "DEMO account ... mode=SIMULATION" for the 14:15 UTC run.
   It conflicts with the later DECISIONS entry (JSUH). Fix the notes before anyone quotes them; the email already
   uses JSUH, based on the JSUH log's own load line.
8. Times: the JZZZ reading in notes is "10:07 UTC", while the JZZZ log's bridge load lines are at 05:13 ET
   (10:13 UTC) and earlier. The email gives only the date, which is safe. Do not add a time until it is reconciled.

Not verified: the raw probe output files themselves (only our notes and the code that prints them), the JSUH
`TD_IsSimulation()` result, and everything in the pasted third-party text about the JTAS login.
