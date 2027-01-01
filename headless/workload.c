// Count primes as a small, deterministic user-space correctness check.
#include <stdio.h>
int main(void) {
    static unsigned char composite[1000001];
    unsigned count = 0;
    for (unsigned p = 2; p <= 1000000; ++p) {
        if (composite[p]) continue;
        ++count;
        if (p <= 1000)
            for (unsigned i = p * p; i <= 1000000; i += p) composite[i] = 1;
    }
    printf("%u\n", count);
    return 0;
}
