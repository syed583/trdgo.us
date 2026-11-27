// Offline regression tests for dll_bridge/QuoteRules.h. Loads nothing from Takion.
#include "../dll_bridge/QuoteRules.h"
#include <cstdio>
#include <cstring>

static int failures = 0;
static void Check(bool ok, const char* name) { if (!ok) { ++failures; std::printf("FAIL: %s\n", name); } }
static bool Is(const char* a, const char* b) { return std::strcmp(a, b) == 0; }

int main() {
    using namespace quote;
    Check(!Valid(0, 0), "zero quote rejected");
    Check(!Valid(0, 100), "zero bid rejected");
    Check(!Valid(100, 0), "zero ask rejected");
    Check(!Valid(101, 100), "crossed quote rejected");
    Check(Valid(100, 100), "locked quote accepted");
    Check(Valid(100, 101), "normal quote accepted");
    Check(!Fresh(0, 50000, 15000), "never quoted is not fresh");
    Check(Fresh(1000, 16000, 15000), "age at limit is fresh");
    Check(!Fresh(1000, 16001, 15000), "age past limit is stale");
    Check(!Fresh(2000, 1000, 15000), "future tick is not fresh");
    // 2026-11-27: 16 Level 1 messages, every value zero, extension not entitled.
    Check(Is(Status(false, 16, 0, 0, 50000, 15000), "NOT_ENTITLED_FOR_EXTENSIONS"), "today's case");
    Check(Is(Status(true, 0, 0, 0, 50000, 15000), "NO_LEVEL1_MESSAGES"), "entitled, silent");
    Check(Is(Status(true, 16, 0, 0, 50000, 15000), "MESSAGES_BUT_NO_VALID_PRICE"), "entitled, zeros");
    Check(Is(Status(true, 16, 3, 49000, 50000, 15000), "LIVE"), "live");
    Check(Is(Status(true, 16, 3, 1000, 50000, 15000), "STALE"), "stale");
    if (failures) { std::printf("%d failure(s)\n", failures); return 1; }
    std::printf("PASS: quote validity, freshness and status rules\n");
    return 0;
}
