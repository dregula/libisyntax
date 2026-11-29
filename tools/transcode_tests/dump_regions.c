// Reference pixels for the chroma study: reads rectangles "x y w h" (level pixel coordinates of libisyntax_read_region) from stdin,
// writes to OUT: int32 W, H (valid size of the level), then per rectangle int32 x0, y0, w, h (clipped to the level) and w*h*3 bytes (R,G,B). Link against the TRUNCATING build (builddir/libisyntax.so, SDK-style YCoCg->RGB).
// Usage: dump_regions FILE LEVEL OUT < rects.txt
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "libisyntax.h"
int main(int argc, char** argv) {
    if (argc < 4) { fprintf(stderr, "usage: dump_regions FILE LEVEL OUT < rects\n"); return 2; }
    libisyntax_init(); isyntax_t* is = NULL;
    if (libisyntax_open(argv[1], 0, &is) != LIBISYNTAX_OK) { fprintf(stderr, "open failed\n"); return 1; }
    isyntax_cache_t* cache = NULL; libisyntax_cache_create("dump", 2000, &cache); libisyntax_cache_inject(cache, is);
    int level = atoi(argv[2]); FILE* out = fopen(argv[3], "wb"); long x, y, w, h;
    const isyntax_level_t* lv = libisyntax_image_get_level(libisyntax_get_wsi_image(is), level); int32_t LW = libisyntax_level_get_width(lv), LH = libisyntax_level_get_height(lv);
    fwrite(&LW, 4, 1, out); fwrite(&LH, 4, 1, out);
    while (scanf("%ld %ld %ld %ld", &x, &y, &w, &h) == 4) {
        if (x < 0) { w += x; x = 0; } if (y < 0) { h += y; y = 0; } if (x + w > LW) w = LW - x; if (y + h > LH) h = LH - y; if (w < 0) w = 0; if (h < 0) h = 0;
        int32_t hd[4] = {(int32_t)x, (int32_t)y, (int32_t)w, (int32_t)h}; fwrite(hd, 4, 4, out); if (!w || !h) continue;
        uint32_t* px = (uint32_t*)malloc((size_t)w * h * 4);
        if (libisyntax_read_region(is, cache, level, x, y, w, h, px, LIBISYNTAX_PIXEL_FORMAT_RGBA) != LIBISYNTAX_OK) { fprintf(stderr, "read_region failed at %ld %ld\n", x, y); return 1; }
        for (long i = 0; i < w * h; i++) { uint8_t rgb[3] = {(uint8_t)(px[i] & 255), (uint8_t)((px[i] >> 8) & 255), (uint8_t)((px[i] >> 16) & 255)}; fwrite(rgb, 1, 3, out); }
        free(px);
    }
    fclose(out); libisyntax_cache_destroy(cache); libisyntax_close(is); return 0;
}
