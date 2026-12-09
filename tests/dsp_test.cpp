// dsp_test.cpp - Squealz engine tests and measurements (no framework). Exit code 0 = all pass.
//
// What it proves: the oversampler is transparent and its latency is what the dry path assumes; the face controls do
// what the maker's sheet says (squeal pitch tables, Drive dead at Comp fully clockwise, the gate cuts small signals,
// Octave Ghost has a strong 2nd harmonic, Velcro sputters); squealing programs sound with no input and Init is silent;
// every program is finite, under full scale and near the bypassed level; Bend off is bit-identical to the stock circuit;
// random parameter abuse stays bounded; CPU on this PC.
#include "squealz_engine.h"
#include "squealz_map.h"

#include <chrono>
#include <cstdio>
#include <string>
#include <vector>

using namespace sq;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL: "); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)
static float FS = 44100.0f;

static void defaults(float* v) { for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i]; }
static sqz::Settings progSettings(const ProgDef& pd)
{
    float v[kNumParams]; defaults(v);
    for (const KV& x : pd.kv) v[x.p] = x.v;
    return toSettings(v);
}
static sqz::Settings initS() { float v[kNumParams]; defaults(v); return toSettings(v); }

struct Out { std::vector<float> L, R; };
static Out run(sqz::Engine& e, const sqz::Settings& s, const std::vector<float>& inL, const std::vector<float>& inR, int blk = 128)
{
    Out o; o.L.resize(inL.size()); o.R.resize(inL.size());
    for (size_t p = 0; p < inL.size(); p += (size_t)blk)
    {
        const int n = (int)std::min((size_t)blk, inL.size() - p);
        e.set(s);
        e.process(&inL[p], &inR[p], &o.L[p], &o.R[p], n);
    }
    return o;
}
static Out run(sqz::Engine& e, const sqz::Settings& s, const std::vector<float>& in) { return run(e, s, in, in); }

static std::vector<float> sine(double f, double sec, float a = 0.3f)
{
    std::vector<float> v((size_t)(sec * FS));
    for (size_t i = 0; i < v.size(); ++i) v[i] = a * (float)std::sin(2.0 * 3.14159265358979 * f * (double)i / FS);
    return v;
}
// the level-check signal: saw notes every 0.5 s with a 0.12 s decay
static std::vector<float> pluck(double sec)
{
    std::vector<float> x((size_t)(sec * FS));
    const double notes[4] = { 110.0, 146.83, 164.81, 98.0 };
    for (size_t i = 0; i < x.size(); ++i)
    {
        const double t = (double)i / FS; const int k = (int)(t / 0.5); const double tt = t - k * 0.5;
        const double ph = std::fmod(tt * notes[k % 4], 1.0);
        x[i] = (float)(0.5 * (2 * ph - 1) * std::exp(-tt / 0.12));
    }
    return x;
}
static double rms(const std::vector<float>& v, size_t a, size_t b)
{
    double s = 0; for (size_t i = a; i < b && i < v.size(); ++i) s += (double)v[i] * v[i];
    return std::sqrt(s / (double)std::max<size_t>(1, b - a));
}
static double db(double x) { return 20.0 * std::log10(x + 1e-12); }
static float peak(const Out& o) { float p = 0; for (size_t i = 0; i < o.L.size(); ++i) p = std::max(p, std::max(std::fabs(o.L[i]), std::fabs(o.R[i]))); return p; }
static bool finite(const Out& o) { for (size_t i = 0; i < o.L.size(); ++i) if (!std::isfinite(o.L[i]) || !std::isfinite(o.R[i])) return false; return true; }

// K-weighting as in the handbook's level_check (BS.1770), so these numbers match it
struct BQ { double b0, b1, b2, a1, a2, z1 = 0, z2 = 0; double run(double x) { double y = b0 * x + z1; z1 = b1 * x - a1 * y + z2; z2 = b2 * x - a2 * y; return y; } };
static double kLoud(const std::vector<float>& L, const std::vector<float>& R, size_t from)
{
    auto mk = [](BQ& s1, BQ& s2) {
        const double pi = 3.14159265358979323846, SR = FS;
        { double f0 = 1681.974450955533, G = 3.999843853973347, Q = 0.7071752369554196;
          double K = std::tan(pi * f0 / SR), Vh = std::pow(10.0, G / 20.0), Vb = std::pow(Vh, 0.4996667741545416);
          double a0 = 1.0 + K / Q + K * K;
          s1.b0 = (Vh + Vb * K / Q + K * K) / a0; s1.b1 = 2.0 * (K * K - Vh) / a0; s1.b2 = (Vh - Vb * K / Q + K * K) / a0;
          s1.a1 = 2.0 * (K * K - 1.0) / a0; s1.a2 = (1.0 - K / Q + K * K) / a0; }
        { double f0 = 38.13547087602444, Q = 0.5003270373238773, K = std::tan(pi * f0 / SR);
          double a0 = 1.0 + K / Q + K * K;
          s2.b0 = 1.0; s2.b1 = -2.0; s2.b2 = 1.0; s2.a1 = 2.0 * (K * K - 1.0) / a0; s2.a2 = (1.0 - K / Q + K * K) / a0; } };
    BQ a1, a2, b1, b2; mk(a1, a2); mk(b1, b2);
    double s = 0; size_t n = 0;
    for (size_t i = 0; i < L.size(); ++i) { const double l = a2.run(a1.run(L[i])), r = b2.run(b1.run(R[i])); if (i >= from) { s += l * l + r * r; ++n; } }
    return -0.691 + 10.0 * std::log10(s / (double)std::max<size_t>(1, n) + 1e-20);
}
static double levelVsBypass(const sqz::Settings& s)
{
    sqz::Engine e; e.prepare(FS); e.set(s); e.reset();
    run(e, s, std::vector<float>((size_t)(2 * FS), 0.0f));
    const std::vector<float> x = pluck(8.0);
    const Out o = run(e, s, x);
    return kLoud(o.L, o.R, (size_t)FS) - kLoud(x, x, (size_t)FS);
}

// pitch by zero crossings of a band-limited signal (good enough for a squeal that is near-periodic)
static double pitchHz(const std::vector<float>& v, size_t a, size_t b)
{
    // remove DC, count rising crossings with hysteresis
    double m = 0; for (size_t i = a; i < b; ++i) m += v[i]; m /= (double)(b - a);
    double r = rms(v, a, b); const double h = 0.2 * r;
    int n = 0; bool low = true; size_t first = 0, last = 0;
    for (size_t i = a; i < b; ++i)
    {
        const double x = v[i] - m;
        if (low && x > h) { low = false; if (n == 0) first = i; last = i; ++n; }
        else if (!low && x < -h) low = true;
    }
    if (n < 3) return 0.0;
    return (double)(n - 1) * FS / (double)(last - first);
}
// magnitude of the k-th harmonic of f in v (Goertzel over a window)
static double harmonic(const std::vector<float>& v, size_t a, size_t b, double f)
{
    const double w = 2.0 * 3.14159265358979 * f / FS;
    double re = 0, im = 0;
    for (size_t i = a; i < b; ++i) { re += v[i] * std::cos(w * (double)i); im += v[i] * std::sin(w * (double)i); }
    return std::sqrt(re * re + im * im) / (double)(b - a);
}

static void testOversampler()
{
    // up then down: the input again, kLatency samples later
    sqz::Upsampler u; sqz::Downsampler d;
    const std::vector<float> x = sine(3000.0, 0.2, 0.5f);
    double err = 0, ref = 0;
    for (size_t i = 0; i < x.size(); ++i)
    {
        float a, b; u.push(x[i], a, b);
        const float y = d.push(a, b);
        if (i >= 200) { const double e = y - x[i - sqz::kLatency]; err += e * e; ref += (double)x[i - sqz::kLatency] * x[i - sqz::kLatency]; }
    }
    const double snr = 10 * std::log10(ref / (err + 1e-30));
    std::printf("oversampler: up+down at 3 kHz matches the input %d samples late, error %.1f dB below it\n", sqz::kLatency, snr);
    CHECK(snr > 60.0, "oversampler not transparent (%.1f dB)", snr);
    // and a 15 kHz tone passes, a tone the up-sampler images to 33 kHz does not alias back
    sqz::Upsampler u2; sqz::Downsampler d2;
    const std::vector<float> h = sine(15000.0, 0.2, 0.5f);
    std::vector<float> y(h.size());
    for (size_t i = 0; i < h.size(); ++i) { float a, b; u2.push(h[i], a, b); y[i] = d2.push(a, b); }
    const double g = db(rms(y, 400, y.size()) / rms(h, 400, h.size()));
    std::printf("oversampler: 15 kHz passes at %+.2f dB\n", g);
    CHECK(std::fabs(g) < 0.5, "15 kHz loses %.2f dB", g);
}

static void testDryLatency()
{
    // Mix 0: the output is the input, kLatency samples late, exactly (the dry delay line)
    sqz::Settings s = initS(); s.mix = 0.0f;
    sqz::Engine e; e.prepare(FS); e.set(s); e.reset();
    const std::vector<float> x = sine(440.0, 0.3);
    const Out o = run(e, s, x);
    double err = 0; for (size_t i = sqz::kLatency; i < x.size(); ++i) err = std::max(err, (double)std::fabs(o.L[i] - x[i - sqz::kLatency]));
    CHECK(err == 0.0, "Mix 0 is not the dry input delayed by the latency (max err %g)", err);
    // On off: the input untouched, at once
    s = initS(); s.on = false;
    sqz::Engine e2; e2.prepare(FS); e2.set(s); e2.reset();
    const Out o2 = run(e2, s, x);
    double err2 = 0; for (size_t i = 0; i < x.size(); ++i) err2 = std::max(err2, (double)std::fabs(o2.L[i] - x[i]));
    CHECK(err2 == 0.0, "bypass is not the input bit for bit (max err %g)", err2);
}

static void testSquealTables()
{
    // no input, gate fully open, comp 10:00, drive noon: STAB sweeps the squeal pitch (and below some point it squeals)
    std::printf("\nSTAB sweep, no input (Gate 7:00, Comp 10:00, Drive 12:00): loop gain, set pitch, measured pitch, level\n");
    const std::vector<float> sil((size_t)(1.5 * FS), 0.0f);
    double lastHz = 1e9;
    for (float st : { 1.0f, 0.9f, 0.8f, 0.7f, 0.6f, 0.5f, 0.4f, 0.3f, 0.2f })
    {
        sqz::Settings s = initS(); s.gate = 0.0f; s.comp = 0.3f; s.drive = 0.5f; s.stab = st;
        sqz::Engine e; e.prepare(FS); e.set(s); e.reset();
        const Out o = run(e, s, sil);
        const double lev = db(rms(o.L, (size_t)(0.8 * FS), o.L.size()));
        const double hz = lev > -40 ? pitchHz(o.L, (size_t)(0.8 * FS), o.L.size()) : 0.0;
        std::printf("  Stab %5.2f (%5.2f o'clock)  L %.2f  set %7.1f Hz  measured %7.1f Hz  %6.1f dBFS\n", st, 7 + st * 10, e.loopGainNow(),
                    e.squealHzNow(), hz, lev);
        if (st >= 0.95f) CHECK(lev < -50, "Stab fully clockwise with the gate open should not squeal (%.1f dBFS)", lev);
        if (st <= 0.7f) CHECK(lev > -30, "Stab %.2f, gate open: expected a squeal (%.1f dBFS)", st, lev);
        if (hz > 0 && st <= 0.7f) { CHECK(hz < lastHz * 1.05, "squeal pitch should fall as Stab comes down"); lastHz = hz; }
    }
    // GATE chokes the squeal: same squealing setting, gate fully clockwise
    {
        sqz::Settings s = initS(); s.gate = 1.0f; s.comp = 0.3f; s.drive = 0.5f; s.stab = 0.65f;
        sqz::Engine e; e.prepare(FS); e.set(s); e.reset();
        const Out o = run(e, s, sil);
        const double lev = db(rms(o.L, (size_t)(0.8 * FS), o.L.size()));
        std::printf("  the same at Stab 0.65 with Gate 5:00: %.1f dBFS (the gate chokes it)\n", lev);
        CHECK(lev < -45, "Gate fully clockwise should choke the squeal (%.1f dBFS)", lev);
    }
    // GATE and DRIVE also move the pitch
    std::printf("Pitch vs GATE / DRIVE at Stab 0.65 (Hz, set):");
    for (float g : { 0.0f, 0.3f }) { sqz::Settings s = initS(); s.gate = g; s.stab = 0.65f; std::printf("  Gate %.1f: %.0f", g, sqz::squealHz(s)); }
    for (float d : { 0.0f, 1.0f }) { sqz::Settings s = initS(); s.gate = 0; s.drive = d; s.stab = 0.65f; std::printf("  Drive %.1f: %.0f", d, sqz::squealHz(s)); }
    std::printf("\n");
}

static void testFaceBehaviour()
{
    const std::vector<float> x = pluck(4.0);
    // DRIVE does nothing with COMP fully clockwise
    {
        sqz::Settings a = initS(); a.comp = 1.0f; a.drive = 0.0f; a.gate = 0.3f;
        sqz::Settings b = a; b.drive = 1.0f;
        const double la = levelVsBypass(a), lb = levelVsBypass(b);
        sqz::Settings c = initS(); c.comp = 0.4f; c.drive = 0.0f; c.gate = 0.3f;
        sqz::Settings d = c; d.drive = 1.0f;
        const double lc = levelVsBypass(c), ld = levelVsBypass(d);
        std::printf("\nDRIVE 0 -> 100: %+.1f dB at Comp 5:00 (pinched), %+.1f dB at Comp 11:00\n", lb - la, ld - lc);
        CHECK(std::fabs(lb - la) < 1.5, "Drive should do (almost) nothing with Comp fully clockwise (%.1f dB)", lb - la);
        CHECK(std::fabs(ld - lc) > 3.0, "Drive should matter at Comp 11:00 (%.1f dB)", ld - lc);
    }
    // the gate: a quiet tone passes with the gate open, is cut with the gate closed
    {
        const std::vector<float> q = sine(220.0, 1.0, 0.01f);
        sqz::Settings o = initS(); o.gate = 0.0f;
        sqz::Settings c = initS(); c.gate = 1.0f;
        sqz::Engine e1, e2; e1.prepare(FS); e2.prepare(FS); e1.set(o); e1.reset(); e2.set(c); e2.reset();
        const Out a = run(e1, o, q), b = run(e2, c, q);
        const double la = db(rms(a.L, (size_t)(0.3 * FS), a.L.size())), lb = db(rms(b.L, (size_t)(0.3 * FS), b.L.size()));
        std::printf("a -40 dBFS tone: %.1f dBFS out with the gate open, %.1f dBFS with it closed\n", la, lb);
        CHECK(la - lb > 20.0, "Gate should cut a quiet tone (open %.1f, closed %.1f)", la, lb);
    }
    // Octave Ghost: a strong 2nd harmonic (the octave up), well above the smooth fuzz's, at guitar-like levels
    double ghost = 0, smooth = 0;
    for (const ProgDef& pd : programs())
    {
        const std::string nm = pd.name;
        if (nm != "Octave Ghost" && nm != "Smooth" && nm != "Init") continue;
        sqz::Settings s = progSettings(pd);
        std::printf("%-13s 220 Hz in, 2nd harmonic against the fundamental:", pd.name);
        double mean = 0;
        for (float a : { 0.06f, 0.12f, 0.25f })
        {
            sqz::Engine e; e.prepare(FS); e.set(s); e.reset();
            const Out o = run(e, s, sine(220.0, 1.0, a));
            const double h1 = harmonic(o.L, (size_t)(0.3 * FS), o.L.size(), 220.0), h2 = harmonic(o.L, (size_t)(0.3 * FS), o.L.size(), 440.0);
            std::printf("  %+.1f dB (%.0f dBFS in)", db(h2 / (h1 + 1e-12)), db(a));
            mean += db(h2 / (h1 + 1e-12)) / 3.0;
        }
        std::printf("\n");
        if (nm == "Octave Ghost") ghost = mean;
        if (nm == "Smooth") smooth = mean;
    }
    CHECK(ghost > -10.0 && ghost > smooth + 10.0, "Octave Ghost should have a strong 2nd harmonic (%.1f dB, Smooth %.1f dB)", ghost, smooth);
    // Velcro sputters: the decay of a note breaks up (many short gaps) instead of fading
    {
        sqz::Settings s; for (const ProgDef& pd : programs()) if (std::string(pd.name) == "Velcro") s = progSettings(pd);
        sqz::Settings sm; for (const ProgDef& pd : programs()) if (std::string(pd.name) == "Smooth") sm = progSettings(pd);
        auto gaps = [&](const sqz::Settings& st) {
            sqz::Engine e; e.prepare(FS); e.set(st); e.reset();
            const Out o = run(e, st, x);
            // count 2 ms windows that are near-silent between 30 and 250 ms after each note
            int g = 0;
            for (int k = 0; k < 8; ++k)
                for (double t = 0.03; t < 0.25; t += 0.002)
                {
                    const size_t a = (size_t)((k * 0.5 + t) * FS), b = a + (size_t)(0.002 * FS);
                    if (rms(o.L, a, b) < 0.01) ++g;
                }
            return g;
        };
        const int gv = gaps(s), gs = gaps(sm);
        std::printf("near-silent 2 ms windows in the note decays: Velcro %d, Smooth %d\n", gv, gs);
        CHECK(gv > gs + 20, "Velcro should sputter (gaps %d vs %d)", gv, gs);
    }
}

static void testPrograms()
{
    std::printf("\nPrograms (pluck level vs bypass, K-weighted like level_check; peak; no-input level)\n");
    const std::vector<float> x = pluck(5.0);
    const std::vector<float> sil((size_t)(2.0 * FS), 0.0f);
    int k = 0;
    for (const ProgDef& pd : programs())
    {
        const sqz::Settings s = progSettings(pd);
        sqz::Engine e; e.prepare(FS); e.set(s); e.reset();
        const Out o = run(e, s, x);
        sqz::Engine e2; e2.prepare(FS); e2.set(s); e2.reset();
        const Out q = run(e2, s, sil);
        const double quiet = db(rms(q.L, (size_t)FS, q.L.size()));
        const double lv = levelVsBypass(s);
        const float pk = peak(o);
        std::printf("  %2d %-24s %+6.1f dB  peak %.2f  silence in -> %6.1f dBFS%s\n", k, pd.name, lv, pk, quiet, pd.squeals ? "  (squeals by design)" : "");
        CHECK(finite(o) && finite(q), "%s not finite", pd.name);
        CHECK(pk <= 1.0f, "%s over full scale", pd.name);
        CHECK(rms(o.L, 0, o.L.size()) > 1e-3, "%s silent", pd.name);
        if (k == 0) CHECK(lv > -1.0 && lv < 1.0, "Init should be within 1 dB of bypass (%.1f)", lv);
        else CHECK(lv > -5.0 && lv < 4.0, "%s level %.1f dB outside -5..+4", pd.name, lv);
        if (pd.squeals) CHECK(quiet > -35.0, "%s should squeal with no input (%.1f dBFS)", pd.name, quiet);
        else CHECK(quiet < -45.0, "%s should be quiet with no input (%.1f dBFS)", pd.name, quiet);
        ++k;
    }
}

static void testBendOffIdentical()
{
    // Bend off with every bend knob at random values == Bend off with them at 0, sample for sample, for every program
    const std::vector<float> x = pluck(1.5);
    sqz::Rng r(99);
    for (const ProgDef& pd : programs())
    {
        sqz::Settings a = progSettings(pd); a.bend = false;
        a.bBattery = a.bHot = a.bBigCap = a.bXTalk = a.bFinger = a.bScratch = 0; a.bPair = 0;
        sqz::Settings b = a;
        b.bBattery = r.uni(); b.bHot = r.uni(); b.bBigCap = r.uni(); b.bXTalk = r.uni(); b.bFinger = r.uni(); b.bScratch = r.uni();
        b.bPair = (int)(r.uni() * 2.99f);
        sqz::Engine e1, e2; e1.prepare(FS); e2.prepare(FS); e1.set(a); e1.reset(); e2.set(b); e2.reset();
        const Out o1 = run(e1, a, x), o2 = run(e2, b, x);
        bool same = true;
        for (size_t i = 0; i < o1.L.size(); ++i) if (o1.L[i] != o2.L[i] || o1.R[i] != o2.R[i]) { same = false; break; }
        CHECK(same, "%s: Bend off is not bit-identical with bend knobs moved", pd.name);
    }
    std::printf("\nBend off: bit-identical to the stock circuit with every bend knob moved (all %d programs)\n", (int)programs().size());
    // each bend changes the sound with Bend on, and stays bounded at full travel
    const char* names[7] = { "Battery", "Hot Ge", "Big Cap", "X-Talk", "Finger", "Scratch", "Pair" };
    for (int k = 0; k < 7; ++k)
    {
        sqz::Settings a = initS(); a.bend = true; a.stab = 0.75f; a.gate = 0.2f;
        sqz::Settings b = a;
        float* f[6] = { &b.bBattery, &b.bHot, &b.bBigCap, &b.bXTalk, &b.bFinger, &b.bScratch };
        if (k < 6) *f[k] = 1.0f; else b.bPair = 1;
        sqz::Engine e1, e2; e1.prepare(FS); e2.prepare(FS); e1.set(a); e1.reset(); e2.set(b); e2.reset();
        const Out o1 = run(e1, a, x), o2 = run(e2, b, x);
        double diff = 0; for (size_t i = 0; i < o1.L.size(); ++i) diff += std::fabs(o1.L[i] - o2.L[i]);
        std::printf("  %-8s at 100 %%: mean |difference| %.4f, peak %.2f\n", names[k], diff / (double)o1.L.size(), peak(o2));
        CHECK(diff / (double)o1.L.size() > 1e-3, "%s does nothing", names[k]);
        CHECK(finite(o2) && peak(o2) <= 1.0f, "%s unbounded", names[k]);
    }
    // all bends at full, every pair
    for (int pr = 0; pr < 3; ++pr)
    {
        sqz::Settings b = initS(); b.bend = true; b.bBattery = b.bHot = b.bBigCap = b.bXTalk = b.bFinger = b.bScratch = 1.0f; b.bPair = pr;
        b.stab = 0.3f; b.gate = 0.0f; b.vol = 1.0f;
        sqz::Engine e; e.prepare(FS); e.set(b); e.reset();
        const Out o = run(e, b, x);
        CHECK(finite(o) && peak(o) <= 1.0f, "all bends full, pair %d: unbounded", pr);
    }
}

static void testStress()
{
    // random parameter changes every block, 30 s, random block sizes 32..512
    sqz::Rng r(1234);
    sqz::Engine e; e.prepare(FS); e.reset();
    const std::vector<float> x = pluck(30.0);
    std::vector<float> oL(512), oR(512);
    float pk = 0; bool ok = true;
    size_t p = 0;
    while (p < x.size())
    {
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i];
        v[kVol] = r.uni() * 100; v[kGate] = r.uni() * 100; v[kComp] = r.uni() * 100; v[kDrive] = r.uni() * 100; v[kStab] = r.uni() * 100;
        v[kOn] = r.uni() < 0.9f; v[kInput] = -24 + 36 * r.uni(); v[kSubs] = (float)(int)(r.uni() * 8.99f); v[kTone] = r.uni() * 100; v[kMix] = r.uni() * 100;
        v[kBend] = r.uni() < 0.5f;
        for (int i = kBBattery; i <= kBScratch; ++i) v[i] = r.uni() < 0.5f ? 0 : r.uni() * 100;
        v[kBPair] = (float)(int)(r.uni() * 2.99f);
        e.set(toSettings(v));
        const int n = (int)std::min<size_t>((size_t)(32 + r.uni() * 480), x.size() - p);
        e.process(&x[p], &x[p], oL.data(), oR.data(), n);
        for (int i = 0; i < n; ++i) { if (!std::isfinite(oL[i]) || !std::isfinite(oR[i])) ok = false; pk = std::max(pk, std::max(std::fabs(oL[i]), std::fabs(oR[i]))); }
        p += (size_t)n;
    }
    std::printf("\nstress: 30 s of random settings every block (32..512 frames): %s, peak %.3f\n", ok ? "finite" : "NOT FINITE", pk);
    CHECK(ok && pk <= 1.0f, "stress failed");
}

static void testCpu()
{
    FS = 48000.0f;
    sqz::Engine e; e.prepare(FS);
    sqz::Settings s = initS(); s.stab = 0.7f; s.gate = 0.0f; s.bend = true; s.bHot = 0.5f; s.bXTalk = 0.5f;
    e.set(s); e.reset();
    const std::vector<float> x = pluck(20.0);
    std::vector<float> oL(256), oR(256);
    const auto t0 = std::chrono::steady_clock::now();
    for (size_t p = 0; p + 256 <= x.size(); p += 256) e.process(&x[p], &x[p], oL.data(), oR.data(), 256);
    const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("\nCPU (this PC, one instance, stereo, 48 kHz, every bend on): %.2f %% of one core (%.0fx real time)\n",
                100.0 * sec / 20.0, 20.0 / sec);
    FS = 44100.0f;
}

int main()
{
    testOversampler();
    testDryLatency();
    testSquealTables();
    testFaceBehaviour();
    testPrograms();
    testBendOffIdentical();
    testStress();
    testCpu();
    std::printf("\n%s (%d failures)\n", fails ? "FAILED" : "ALL PASS", fails);
    return fails ? 1 : 0;
}
