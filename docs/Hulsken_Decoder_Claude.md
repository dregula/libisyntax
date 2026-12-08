Moved out of [CLAUDE.md](../CLAUDE.md). Function names are used instead of line numbers; any `isyntax.c:NNNN` citation refers to commit `92471db`.

Read this before touching `isyntax_hulsken_decompress` (the long description above that function in `src/isyntax/isyntax.c` covers the same ground in more detail).

# Hulsken decoder: `isyntax_hulsken_decompress`

Per-codeblock pipeline, all little-endian and LSB-first:

1. **Header**
   - v1: `u32 serialized_length`, `u8 zerorun_symbol`, `u8 zero_counter_bits`.
   - v2: 1 or 3 `u16` **bitmasks** (one per coefficient), then the same two bytes, then a **bitplane seektable** (`log2(len)+5` bits per pointer). The serialized length is derived as `popcount(masks) × w·h/8`.
2. **Huffman table**: serialized tree, where bit 0 = descend and bit 1 = leaf followed by an 8-bit symbol. Codes are read LSB-first. Decoding uses an 11-bit fast table plus a slow path for longer codes.
3. **Huffman + zero-run RLE** decode to a byte buffer that is the concatenation of **bitplanes** (`w·h/8` bytes each, 1 bit per coefficient).
   - The `zerorun_symbol` is followed by a `zero_counter_bits` counter.
   - Counter 0 means an escaped literal symbol.
   - Consecutive zero-run symbols concatenate their counters into a wider count.
   - v2 stores count−1.
4. **Bitmask**: bit `i` says whether bitplane `i` of that coefficient is present at all. Absent planes are all-zero and are not stored. In v1 the masks are at the end of the decompressed data when planes are missing. In v2 they are in the header.
   - v1 plane order per coefficient: `bit0 = sign`, then LSB→MSB (`shift = i-1`).
   - v2 plane order: sign, then MSB→LSB, interleaved across the coefficients (`shift = 15-i`).
5. **Unpack** bitplanes into `u16` words (SIMD bit-spread, the `0x8040201008040201` multiply in `isyntax_hulsken_decompress`), reorder 16 consecutive values into 4×4 areas then raster rows (the "Reshuffle 4x2 snake-order" loop). Each bitplane byte is one 4×2 area (the webinar's "symbol"), so 16 consecutive values (two bytes) form a 4×4 area. The "snake" order is not visible in the code, which copies rows without reversing them. See Third_Party_Documentation.md section 2.4, then convert **sign-magnitude → two's complement** (bit 15 = sign).

Output is `coeff_count × w × h` `i16` values. In `coeff_h`, order is HL, LH, HH (offsets 0, +stride, +2·stride).

**This stage (4, plus the sign-magnitude form) is where quantization and deadzone must be visible**: which bitplanes are present, and how sparse the high planes are.
