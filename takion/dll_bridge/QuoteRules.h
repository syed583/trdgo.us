#pragma once
// Pure quote rules, no SDK types, so they can be tested offline (tests/quote_rules_test.cpp).
// Values are the SDK's compact prices: zero means "no price". Only comparisons are made here.
namespace quote {

// A quote may price an order only if both sides exist and the book is not crossed.
inline bool Valid(unsigned int bid, unsigned int ask) { return bid != 0 && ask != 0 && ask >= bid; }

// validTick is the time of the last VALID quote (0 = never). A later invalid update must not refresh it.
inline bool Fresh(unsigned long long validTick, unsigned long long now, unsigned long long maxAge) {
    return validTick != 0 && now >= validTick && now - validTick <= maxAge;
}

// One word saying where market data stops. Order matters: the entitlement explains the zeros.
inline const char* Status(bool extensionEntitledL1, unsigned long long messages, unsigned long long validQuotes,
                          unsigned long long validTick, unsigned long long now, unsigned long long maxAge) {
    if (validQuotes && Fresh(validTick, now, maxAge)) return "LIVE";
    if (validQuotes) return "STALE";
    if (!extensionEntitledL1) return "NOT_ENTITLED_FOR_EXTENSIONS";
    if (!messages) return "NO_LEVEL1_MESSAGES";
    return "MESSAGES_BUT_NO_VALID_PRICE";
}

}
