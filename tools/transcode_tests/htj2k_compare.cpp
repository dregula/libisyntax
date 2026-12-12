// HTJ2K (OpenJPH) versus JPEG 2000 EBCOT (OpenJPEG) on real transcoder frames. New analysis tool; the decoder and transcoder are untouched.
//
//   htj2k_compare OUT.csv FILE.coef [FILE.coef ...]       (frames dumped by: isyntax_strip_transcode ... --dump k ty tx DIR; names cpp_L<k>_<ty>_<tx>.coef)
//
// A .coef file is the transcoder's own Tier-1 input: 3 planes of F*F int32 (F = 256), Mallat layout, wavelet-domain colour converted (YBR_RCT).
// Per frame (single thread, best of REPS):
//   A  OpenJPEG, patched coefficient input (production route)       -> bytes, time
//   P  the pixels = stock OpenJPEG decode of A (inverse RCT, 8 bit)  [if the coefficients lie outside what 8-bit RGB can produce the decode clamps: flagged 'clip']
//   B  OpenJPEG stock encode of P (RCT, 5/3, 6 resolutions, 64x64)   -> bytes, time (includes OpenJPEG's own forward DWT + RCT)
//   H  OpenJPH HTJ2K reversible encode of P (RCT, 5/3, 5 decompositions, 64x64) -> bytes, time (includes its forward DWT + RCT)
//   C  OpenJPH HTJ2K with the patched COEFFICIENT INPUT (ext/openjph-0.26.0 + patches/openjph-0.26.0-coefficient-input.patch): the .coef frame is pushed band by band, no DWT/RCT -> bytes, time
// Checks: C == H byte for byte when the frame is not clipped (proves band mapping and header equality); C decodes (OpenJPEG) to P; B == A byte for byte when the frame is not clipped (same coefficients); H decodes back to P with OpenJPH; H decodes to P with OpenJPEG (viewer-compat proxy).
// The A and B+H comparison is fair for bytes; for time compare B with H (both include a forward DWT), and A shows what the coefficient-input patch saves.
#include <openjph/ojph_codestream.h>
#include <openjph/ojph_file.h>
#include <openjph/ojph_mem.h>
#include <openjph/ojph_params.h>
#include <openjpeg.h>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <algorithm>
typedef int32_t i32;
static const int F = 256, REPS = 3;
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

struct MS { std::vector<uint8_t>* b; size_t pos; };
static OPJ_SIZE_T ms_write(void* p, OPJ_SIZE_T n, void* u) { MS* m = (MS*)u; if (m->pos + n > m->b->size()) m->b->resize(m->pos + n); memcpy(m->b->data() + m->pos, p, n); m->pos += n; return n; }
static OPJ_SIZE_T ms_read(void* p, OPJ_SIZE_T n, void* u) { MS* m = (MS*)u; if (m->pos >= m->b->size()) return (OPJ_SIZE_T)-1; size_t k = std::min((size_t)n, m->b->size() - m->pos); memcpy(p, m->b->data() + m->pos, k); m->pos += k; return k; }
static OPJ_OFF_T ms_skip(OPJ_OFF_T n, void* u) { MS* m = (MS*)u; long long np = (long long)m->pos + n; if (np < 0) return -1; if ((size_t)np > m->b->size()) m->b->resize(np); m->pos = np; return n; }
static OPJ_BOOL ms_seek(OPJ_OFF_T p, void* u) { MS* m = (MS*)u; if (p < 0) return OPJ_FALSE; if ((size_t)p > m->b->size()) m->b->resize(p); m->pos = p; return OPJ_TRUE; }
static void quiet(const char*, void*) {}

// OpenJPEG encode. coef_mode: data are coefficients (patched library), else 3 planes of pixels (stock path).
static bool opj_encode(const i32* data, bool coef_mode, std::vector<uint8_t>& out) {
    opj_cparameters_t p; opj_set_default_encoder_parameters(&p);
    p.tcp_numlayers = 1; p.cp_disto_alloc = 1; p.tcp_rates[0] = 0; p.irreversible = 0; p.tcp_mct = 1; p.numresolution = 6; p.cblockw_init = 64; p.cblockh_init = 64; p.cod_format = 0;
    opj_image_cmptparm_t cp[3]; memset(cp, 0, sizeof cp); for (int c = 0; c < 3; c++) { cp[c].dx = cp[c].dy = 1; cp[c].w = cp[c].h = F; cp[c].prec = 8; cp[c].sgnd = 0; }
    opj_image_t* im = opj_image_create(3, cp, OPJ_CLRSPC_SRGB); im->x0 = im->y0 = 0; im->x1 = im->y1 = F;
    if (!coef_mode) for (int c = 0; c < 3; c++) memcpy(im->comps[c].data, data + (size_t)c * F * F, (size_t)F * F * 4);
    opj_codec_t* cd = opj_create_compress(OPJ_CODEC_J2K); opj_set_error_handler(cd, quiet, nullptr); opj_set_warning_handler(cd, quiet, nullptr);
    bool ok = opj_setup_encoder(cd, &p, im); if (ok && coef_mode) ok = opj_set_coefficient_input(cd, 1);
    out.clear(); MS ms{&out, 0}; opj_stream_t* st = opj_stream_create(1 << 16, OPJ_FALSE);
    opj_stream_set_write_function(st, ms_write); opj_stream_set_skip_function(st, ms_skip); opj_stream_set_seek_function(st, ms_seek); opj_stream_set_user_data(st, &ms, nullptr);
    if (ok && coef_mode) ok = opj_start_compress(cd, im, st) && opj_write_tile(cd, 0, (OPJ_BYTE*)data, (OPJ_UINT32)((size_t)F * F * 3 * 4), st) && opj_end_compress(cd, st);
    else if (ok) ok = opj_start_compress(cd, im, st) && opj_encode(cd, st) && opj_end_compress(cd, st);
    opj_stream_destroy(st); opj_destroy_codec(cd); opj_image_destroy(im); return ok;
}
static bool opj_decode_planes(const uint8_t* cs, size_t n, std::vector<i32>& planes) {   // handles EBCOT and HT codestreams (OpenJPEG 2.5 decodes HT)
    std::vector<uint8_t> copy(cs, cs + n); MS ms{&copy, 0}; opj_stream_t* st = opj_stream_create(1 << 16, OPJ_TRUE);
    opj_stream_set_read_function(st, ms_read); opj_stream_set_skip_function(st, ms_skip); opj_stream_set_seek_function(st, ms_seek); opj_stream_set_user_data(st, &ms, nullptr); opj_stream_set_user_data_length(st, copy.size());
    opj_dparameters_t dp; opj_set_default_decoder_parameters(&dp); opj_codec_t* cd = opj_create_decompress(OPJ_CODEC_J2K); opj_set_error_handler(cd, quiet, nullptr); opj_set_warning_handler(cd, quiet, nullptr);
    opj_setup_decoder(cd, &dp); opj_image_t* im = nullptr; bool ok = opj_read_header(st, cd, &im) && opj_decode(cd, st, im) && im && im->numcomps == 3;
    if (ok) { planes.resize((size_t)F * F * 3); for (int c = 0; c < 3; c++) for (size_t i = 0; i < (size_t)F * F; i++) planes[c * (size_t)F * F + i] = im->comps[c].data[i]; }
    opj_stream_destroy(st); opj_destroy_codec(cd); if (im) opj_image_destroy(im); return ok;
}

// OpenJPH HTJ2K reversible encode of 3 planes of 8-bit pixels with RCT.
static bool ojph_encode(const i32* px, std::vector<uint8_t>& out) {
    ojph::codestream cs;
    ojph::param_siz siz = cs.access_siz();
    siz.set_image_extent(ojph::point(F, F)); siz.set_image_offset(ojph::point(0, 0)); siz.set_tile_size(ojph::size(F, F)); siz.set_tile_offset(ojph::point(0, 0));
    siz.set_num_components(3); for (int c = 0; c < 3; c++) siz.set_component(c, ojph::point(1, 1), 8, false);
    ojph::param_cod cod = cs.access_cod();
    cod.set_num_decomposition(5); cod.set_block_dims(64, 64); cod.set_progression_order("LRCP"); cod.set_color_transform(true); cod.set_reversible(true);
    cs.set_planar(false);
    ojph::mem_outfile mo; mo.open(1 << 16);
    cs.write_headers(&mo);
    ojph::ui32 nc = 0; ojph::line_buf* line = cs.exchange(nullptr, nc);
    for (int y = 0; y < F; y++) for (int k = 0; k < 3; k++) { memcpy(line->i32, px + (size_t)nc * F * F + (size_t)y * F, F * 4); line = cs.exchange(line, nc); }
    cs.flush(); out.assign(mo.get_data(), mo.get_data() + mo.get_used_size()); cs.close(); return true;
}
// Same codestream parameters as ojph_encode, but the coefficients (Mallat layout, as the transcoder's Tier-1 input) are pushed per subband.
static bool ojph_encode_coef(const i32* coef, std::vector<uint8_t>& out, std::string* err = nullptr) {
    try {
        ojph::codestream cs;
        ojph::param_siz siz = cs.access_siz();
        siz.set_image_extent(ojph::point(F, F)); siz.set_image_offset(ojph::point(0, 0)); siz.set_tile_size(ojph::size(F, F)); siz.set_tile_offset(ojph::point(0, 0));
        siz.set_num_components(3); for (int c = 0; c < 3; c++) siz.set_component(c, ojph::point(1, 1), 8, false);
        ojph::param_cod cod = cs.access_cod();
        cod.set_num_decomposition(5); cod.set_block_dims(64, 64); cod.set_progression_order("LRCP"); cod.set_color_transform(true); cod.set_reversible(true);
        cs.set_planar(false);
        ojph::mem_outfile mo; mo.open(1 << 16);
        cs.write_headers(&mo);
        std::vector<i32> row(F);
        for (int c = 0; c < 3; c++) {
            const i32* A = coef + (size_t)c * F * F;
            for (int y = 0; y < F >> 5; y++) { for (int x = 0; x < F >> 5; x++) row[x] = A[y * F + x]; cs.push_subband_row(c, 0, 0, row.data()); }   // LL (8 x 8)
            for (int r = 1; r <= 5; r++) { int n = F >> (6 - r);                                                                                  // resolution r: bands n x n
                for (int b = 1; b <= 3; b++) {                                                                                                    // 1 HL (top right), 2 LH (bottom left), 3 HH (bottom right)
                    int oy = (b == 2 || b == 3) ? n : 0, ox = (b == 1 || b == 3) ? n : 0;
                    for (int y = 0; y < n; y++) { for (int x = 0; x < n; x++) row[x] = A[(oy + y) * F + ox + x]; cs.push_subband_row(c, r, b, row.data()); } } }
        }
        cs.flush(); out.assign(mo.get_data(), mo.get_data() + mo.get_used_size()); cs.close(); return true;
    } catch (const std::exception& e) { if (err) *err = e.what(); return false; }
}
static bool ojph_decode(const std::vector<uint8_t>& cs_bytes, std::vector<i32>& planes) {
    ojph::codestream cs; ojph::mem_infile mi; mi.open(cs_bytes.data(), cs_bytes.size());
    cs.read_headers(&mi); cs.set_planar(false); cs.create();
    planes.assign((size_t)F * F * 3, 0);
    for (int y = 0; y < F; y++) for (int k = 0; k < 3; k++) { ojph::ui32 comp = 0; ojph::line_buf* l = cs.pull(comp); memcpy(planes.data() + (size_t)comp * F * F + (size_t)y * F, l->i32, F * 4); }
    cs.close(); return true;
}
template <class Fn> static double best_time(Fn fn) { double b = 1e30; for (int r = 0; r < REPS; r++) { double t = now(); fn(); b = std::min(b, now() - t); } return b; }

int main(int argc, char** argv) {
    if (argc < 3) { fprintf(stderr, "usage: htj2k_compare OUT.csv FILE.coef...\n"); return 2; }
    FILE* csv = fopen(argv[1], "w"); fprintf(csv, "file,layer,clip,bytes_A_ebcot_coef,bytes_B_ebcot_pix,bytes_H_htj2k,bytes_C_htj2k_coef,ms_A,ms_B,ms_H,ms_C,B_eq_A,C_eq_H,C_opj_ok,H_ojph_ok,H_opj_ok\n");
    double sA = 0, sB = 0, sH = 0, sC = 0, tA = 0, tB = 0, tH = 0, tC = 0; long c_fail = 0, c_neq = 0, c_bad = 0, c_used = 0; long n = 0, nclip = 0, bad = 0, nlayer[8] = {0};
    for (int a = 2; a < argc; a++) {
        std::vector<i32> coef((size_t)F * F * 3); FILE* f = fopen(argv[a], "rb"); if (!f || fread(coef.data(), 4, coef.size(), f) != coef.size()) { fprintf(stderr, "bad %s\n", argv[a]); return 1; } fclose(f);
        int layer = -1; const char* b = strstr(argv[a], "cpp_L"); if (b) layer = atoi(b + 5);
        std::vector<uint8_t> A, B, H, C; std::vector<i32> px, d1, d2;
        if (!opj_encode(coef.data(), true, A)) { fprintf(stderr, "A failed %s\n", argv[a]); return 1; }
        if (!opj_decode_planes(A.data(), A.size(), px)) { fprintf(stderr, "decode failed %s\n", argv[a]); return 1; }
        double ta = best_time([&] { opj_encode(coef.data(), true, A); });
        double tb = best_time([&] { opj_encode(px.data(), false, B); });
        double th = best_time([&] { ojph_encode(px.data(), H); });
        bool clip = false; { std::vector<uint8_t> A2; opj_encode(px.data(), false, A2); clip = A2 != A; }       // pixels reproduce A only if nothing was clamped
        bool eq = (B == A);
        std::string cerr_; bool c_ok = ojph_encode_coef(coef.data(), C, &cerr_); double tc = c_ok ? best_time([&] { ojph_encode_coef(coef.data(), C); }) : 0;
        if (!c_ok) { c_fail++; fprintf(stderr, "C failed %s: %s\n", argv[a], cerr_.c_str()); }
        bool ceqh = c_ok && C == H; std::vector<i32> d3; bool copj = c_ok && opj_decode_planes(C.data(), C.size(), d3) && d3 == px; if (c_ok && !copj) c_bad++;
        bool ok1 = ojph_decode(H, d1) && d1 == px, ok2 = opj_decode_planes(H.data(), H.size(), d2) && d2 == px;
        if (!ok1 || !ok2) bad++;
        fprintf(csv, "%s,%d,%d,%zu,%zu,%zu,%zu,%.3f,%.3f,%.3f,%.3f,%d,%d,%d,%d,%d\n", argv[a], layer, clip, A.size(), B.size(), H.size(), C.size(), ta * 1e3, tb * 1e3, th * 1e3, tc * 1e3, eq, ceqh, copj, ok1, ok2);
        if (c_ok) { c_used++; sC += C.size(); tC += tc; if (!clip && !ceqh) c_neq++; }
        if (clip) { nclip++; continue; }                         // clipped frames: P is not the frame the pipeline codes; excluded from the totals
        n++; sA += A.size(); sB += B.size(); sH += H.size(); tA += ta; tB += tb; tH += th; if (layer >= 0 && layer < 8) nlayer[layer]++;
    }
    fclose(csv);
    printf("frames used %ld (clipped, excluded %ld), HT decode failures %ld\n", n, nclip, bad);
    printf("bytes: EBCOT %.0f (pixel route %.0f), HTJ2K %.0f  -> HT/EBCOT = %.3f\n", sA, sB, sH, sH / sA);
    printf("coefficient-input HTJ2K (route C): %ld frames encoded, %ld failed (range guard), %ld not byte-identical to the pixel route H among unclipped frames, %ld not decoding to P with OpenJPEG; bytes %.0f (all encoded frames), time %.3f s\n", c_used, c_fail, c_neq, c_bad, sC, tC);
    printf("time (single thread, best of %d, sum): OpenJPEG coefficient input %.3f s, OpenJPEG from pixels %.3f s, OpenJPH from pixels %.3f s -> speed-up of HT over OpenJPEG pixel route %.2fx; over coefficient route %.2fx\n", REPS, tA, tB, tH, tB / tH, tA / tH);
    return (bad || c_neq || c_bad) ? 1 : 0;
}
