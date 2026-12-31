#include <stdint.h>

int32_t utf8_length_fixed(const char* src) {
    if (!src) return -1;
    const uint8_t* p = (const uint8_t*)src;
    while (*p) {
        uint8_t c = *p++;
        if (c < 0x80) continue;
        uint8_t b1 = *p;
        if ((b1 & 0xC0) != 0x80) return -1;
        int n = 0;
        if (c >= 0xC2 && c < 0xE0) {
            n = 1;
        } else if (c >= 0xE0 && c < 0xF0) {
            if ((c == 0xE0 && b1 < 0xA0) || (c == 0xED && b1 >= 0xA0)) return -1;
            n = 2;
        } else if (c >= 0xF0 && c <= 0xF4) {
            if ((c == 0xF0 && b1 < 0x90) || (c == 0xF4 && b1 >= 0x90)) return -1;
            n = 3;
        } else {
            return -1;
        }
        p++;
        while (--n) {
            if ((*p++ & 0xC0) != 0x80) return -1;
        }
    }
    return (int32_t)(p - (const uint8_t*)src);
}
