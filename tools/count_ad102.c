/* Offline AD102 count cross-check. No operating-system or GPU interfaces. */
#include <stdio.h>

enum { GPCS = 12, TPCS = 6, SM_PER_TPC = 2 };

static int parse_word(const char *p, unsigned radix, unsigned bound, unsigned *out)
{
    if (radix == 16) {
        if (p[0] != '0' || (p[1] != 'x' && p[1] != 'X'))
            return 0;
        p += 2;
    }
    if (*p == '\0')
        return 0;
    unsigned v = 0;
    unsigned digits = 0;
    while (*p) {
        unsigned d;
        if (*p >= '0' && *p <= '9')
            d = (unsigned)(*p - '0');
        else if (*p >= 'A' && *p <= 'F')
            d = (unsigned)(*p - 'A') + 10u;
        else if (*p >= 'a' && *p <= 'f')
            d = (unsigned)(*p - 'a') + 10u;
        else
            return 0;
        /* Caller bounds are at most 4096, so this product fits unsigned. */
        if (++digits > 8 || d >= radix || v * radix + d >= bound)
            return 0;
        v = v * radix + d;
        ++p;
    }
    *out = v;
    return 1;
}

int main(int argc, char **argv)
{
    unsigned reported = 0, groups = 0;
    if (argc != GPCS + 3 ||
        !parse_word(argv[1], 10, GPCS * TPCS * SM_PER_TPC + 1, &reported) ||
        !reported || !parse_word(argv[2], 16, 1u << GPCS, &groups)) {
        fputs("usage: count_ad102 expected_sm 0xSTAT_GPC 0xSTATUS0 ... 0xSTATUS11\n", stderr);
        return 2;
    }
    unsigned active = 0;
    for (unsigned g = 0; g < GPCS; ++g) {
        unsigned status = 0;
        if (!parse_word(argv[3 + g], 16, 1u << TPCS, &status)) {
            fprintf(stderr, "Invalid STATUS for GPC%u\n", g);
            return 2;
        }
        if (groups & (1u << g))
            continue;
        for (unsigned t = 0; t < TPCS; ++t)
            if (!(status & (1u << t)))
                ++active;
    }
    printf("tpc=%u sm=%u expected=%u\n", active, active * SM_PER_TPC, reported);
    return active * SM_PER_TPC == reported ? 0 : 1;
}
