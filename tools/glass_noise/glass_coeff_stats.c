// Read-only analysis tool (new file, decoder untouched): per level-0 tile, the histogram of |stored coefficient| for every finest-scale band and the mean luma of the decoded tile,
// to measure what the Philips Q2 quantizer leaves in glass-only tiles (noise tail beyond the deadzone). Uses only the public libisyntax API.
//   build: gcc -O2 -I src -o build-ssse3/glass_coeff_stats tools/glass_noise/glass_coeff_stats.c -Lbuild-ssse3 -lisyntax -Wl,-rpath,'$ORIGIN' -lm
//   run:   build-ssse3/glass_coeff_stats FILE.isyntax [stride=1] > out.csv      (stride k: every k-th tile in x and y)
// CSV columns: tx,ty,allzero,meanY,frac_lt_210, then for color Y,Co,Cg and band HL,LH,HH seven counts of |c| = 1, 2, 3, 4, 5-8, 9-16, >16 (63 columns).
// meanY = mean of (R + 2G + B)/4 over the 256 x 256 pixels of the tile from libisyntax_tile_read (the build used for pixels is recorded by the caller).
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "libisyntax.h"

int main(int argc, char** argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s FILE [stride]\n", argv[0]); return 1; }
    int stride = argc > 2 ? atoi(argv[2]) : 1; if (stride < 1) stride = 1;
    libisyntax_init();
    isyntax_t* isx; if (libisyntax_open(argv[1], 0, &isx) != LIBISYNTAX_OK) { fprintf(stderr, "cannot open\n"); return 1; }
    const isyntax_level_t* lv = libisyntax_image_get_level(libisyntax_get_wsi_image(isx), 0);
    int64_t w = libisyntax_level_get_width_in_tiles(lv), h = libisyntax_level_get_height_in_tiles(lv);
    int bw = libisyntax_get_block_width(isx), bh = libisyntax_get_block_height(isx), tw = libisyntax_get_tile_width(isx), th = libisyntax_get_tile_height(isx);
    isyntax_cache_t* cache; libisyntax_cache_create("glass", 4000, &cache); libisyntax_cache_inject(cache, isx);
    int16_t* co = malloc(9 * (size_t)bw * bh * sizeof(int16_t)); uint32_t* px = malloc((size_t)tw * th * 4);
    fprintf(stderr, "level 0: %lld x %lld tiles, block %d x %d, tile %d x %d, stride %d\n", (long long)w, (long long)h, bw, bh, tw, th, stride);
    for (int64_t ty = 0; ty < h; ty += stride) {
        for (int64_t tx = 0; tx < w; tx += stride) {
            int32_t zero = 0;
            if (libisyntax_tile_read_coefficients(isx, 0, tx, ty, LIBISYNTAX_COEFFICIENTS_H, co, &zero) != LIBISYNTAX_OK) continue;
            if (libisyntax_tile_read(isx, cache, 0, tx, ty, px, LIBISYNTAX_PIXEL_FORMAT_RGBA) != LIBISYNTAX_OK) continue;
            double sum = 0; long dark = 0; size_t np = (size_t)tw * th;
            for (size_t i = 0; i < np; ++i) { uint32_t v = px[i]; int r = v & 255, g = (v >> 8) & 255, b = (v >> 16) & 255; int y = (r + 2 * g + b) >> 2; sum += y; dark += y < 210; }
            printf("%lld,%lld,%d,%.2f,%.4f", (long long)tx, (long long)ty, zero, sum / np, (double)dark / np);
            for (int band = 0; band < 9; ++band) {
                long bin[7] = {0}; const int16_t* p = co + (size_t)band * bw * bh;
                for (size_t i = 0; i < (size_t)bw * bh; ++i) { int a = p[i] < 0 ? -p[i] : p[i]; if (!a) continue; bin[a <= 4 ? a - 1 : a <= 8 ? 4 : a <= 16 ? 5 : 6]++; }
                for (int k = 0; k < 7; ++k) printf(",%ld", bin[k]);
            }
            printf("\n");
        }
        if (ty % 8 == 0) fprintf(stderr, "row %lld / %lld\n", (long long)ty, (long long)h);
    }
    return 0;
}
