// squealz_engine.h - Squealz DSP: a gated, sputtering, self-oscillating two-transistor germanium fuzz in the style of
// the Fuzz Factory pedal. No framework dependency (the tests build it on its own).
//
// SPDX-License-Identifier: MIT
//
// Signal flow, per channel (L and R are two copies of the circuit with slightly different parts, see Mismatch):
//
//   in -> Input trim -> input coupling cap (high-pass, SUBS sets it)
//      -> 2x oversampling (half-band FIR)
//      -> (+ the circuit's own feedback, band-passed at the squeal pitch, + a little thermal noise)
//      -> Q1: germanium stage. Gain falls as COMP goes up; its bias point is set by the supply (STAB), pulled down by
//             GATE (a dead zone: small signals, hiss and the end of a note fall into cut-off) and pushed down further
//             by the stage's own output envelope (COMP: how much and how slowly the bias shifts = attack vs squash)
//      -> Miller roll-off, interstage coupling (SUBS), COMP fully clockwise "pinches" (thin, nasal, DRIVE stops working)
//      -> Q2: germanium stage, gain = DRIVE, saturation level = the supply (STAB), which sags with the signal when
//             STAB is low (soft and squishy)
//      -> Miller roll-off, output coupling cap
//      -> feedback tap: a resonant band-pass whose pitch STAB, GATE, DRIVE, COMP and SUBS all move, fed back to Q1.
//         Its loop gain rises as STAB comes down: past 1 the circuit squeals by itself, with or without input
//      -> 2x decimation -> TONE (one-pole low-pass, 100 = out of circuit) -> VOL -> soft limiter above -2 dBFS (ceiling 0.92)
//   out = MIX of that and the dry input (delayed by the oversampler's latency); ON is a true-bypass footswitch with a
//   5 ms crossfade.
//
// Behavioural model, not a SPICE netlist: the maker publishes no schematic or values, and a per-sample Newton solve of
// two Ebers-Moll transistors did not fit the CPU budget of the MPC's ARM cores. What is kept is the pedal's point:
// five bias controls that fight each other, a gate that is a bias dead zone, a supply that starves, and squeal that
// comes out of a real loop (gain x band-pass), not a mixed-in oscillator. Every number is our reading (docs/DESIGN.md).
//
// Realtime: nothing allocated, locked or logged in process(); expensive maths (pow, exp, tan) only every 16 samples.
//
// BENT (Bend on only; Bend off is the stock circuit bit for bit, all bends draw from their own random generator):
//   Battery  a dying 9 V cell: lower supply that sags on every note and recovers slowly (gasps, choke)
//   Hot Ge   a hot, leaky transistor: leakage up, the bias and the squeal pitch drift with "temperature"
//   Big Cap  a much bigger cap swapped into the feedback network: the squeal drops up to three octaves (growl)
//   X-Talk   a bodge wire between the two channels' feedback nodes: the two squeals pull on each other
//   Finger   a finger on Q1's base: mains hum into the bias, body capacitance pulls the squeal pitch down
//   Scratch  a scratchy pot: the wiper lifts at random, crackles and drop-outs
//   Pair     the transistors: Ge (stock) / Si (no leakage, harder knee, hotter) / Ge+Si (Q1 Ge, Q2 Si)

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace sqz {

constexpr float kPi = 3.14159265358979f;

inline float clampf(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }
inline float smoothstep(float e0, float e1, float x)
{
    const float t = clampf((x - e0) / (e1 - e0), 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

struct Rng
{
    uint32_t s;
    explicit Rng(uint32_t seed = 1u) : s(seed ? seed : 1u) {}
    float next()                                    // -1 .. 1
    {
        s ^= s << 13; s ^= s >> 17; s ^= s << 5;
        return (float)(int32_t)s * (1.0f / 2147483648.0f);
    }
    float uni() { return 0.5f + 0.5f * next(); }     // 0 .. 1
};

// ---- the half-band FIR (47 taps, Kaiser window) for 2x up / down sampling ----------------------------------------
constexpr int kHbTaps = 47;                 // h[-23 .. 23]
constexpr int kHbHalf = 23;
constexpr int kHbOdd = 24;                  // the nonzero taps at odd offsets
constexpr int kLatency = 23;                // up (11.5) + down (11.5) base-rate samples

struct HalfBand
{
    float c[kHbOdd];                        // c[i] = h[2i - 23], i = 0..23 (odd offsets -23 .. 23)
    HalfBand()
    {
        auto i0 = [](double x) { double s = 1.0, t = 1.0; for (int k = 1; k < 30; ++k) { t *= (x / (2.0 * k)) * (x / (2.0 * k)); s += t; } return s; };
        const double beta = 8.0;
        double sum = 0.0;
        for (int i = 0; i < kHbOdd; ++i)
        {
            const int k = 2 * i - kHbHalf;
            const double r = (double)k / (double)kHbHalf;
            const double w = i0(beta * std::sqrt(std::max(0.0, 1.0 - r * r))) / i0(beta);
            const double h = std::sin(3.14159265358979 * k / 2.0) / (3.14159265358979 * k) * w;
            c[i] = (float)h;
            sum += h;
        }
        for (float& x : c) x = (float)(x * (0.5 / sum));        // DC gain of the whole filter = 1
    }
};

inline const HalfBand& halfBand() { static const HalfBand hb; return hb; }

struct Upsampler
{
    float hist[2 * kHbOdd] = {};            // base-rate history, written twice so a read is never wrapped
    int pos = 0;
    void reset() { std::fill(hist, hist + 2 * kHbOdd, 0.0f); pos = 0; }
    // one base-rate sample in, two oversampled samples out (in time order)
    void push(float x, float& y0, float& y1)
    {
        pos = pos == 0 ? kHbOdd - 1 : pos - 1;
        hist[pos] = x; hist[pos + kHbOdd] = x;
        const float* h = hist + pos;        // h[j] = x[n - j]
        const float* c = halfBand().c;
        float acc = 0.0f;
        for (int i = 0; i < kHbOdd; ++i) acc += c[i] * h[i];
        y0 = 2.0f * acc;                    // the even output: odd taps over x[n .. n-23]
        y1 = h[11];                         // the odd output: the centre tap (x[n-11])
    }
};

struct Downsampler
{
    float ev[2 * kHbOdd] = {};              // even oversampled samples
    float od[2 * 13] = {};                  // odd ones (only the one 12 base samples back is read)
    int pe = 0, po = 0;
    void reset() { std::fill(ev, ev + 2 * kHbOdd, 0.0f); std::fill(od, od + 26, 0.0f); pe = po = 0; }
    float push(float w0, float w1)          // w0 = w[2n], w1 = w[2n+1]; returns y[n]
    {
        pe = pe == 0 ? kHbOdd - 1 : pe - 1;
        ev[pe] = w0; ev[pe + kHbOdd] = w0;
        const float* e = ev + pe;
        const float* c = halfBand().c;
        float acc = 0.0f;
        for (int i = 0; i < kHbOdd; ++i) acc += c[i] * e[i];
        po = po == 0 ? 12 : po - 1;
        od[po] = w1; od[po + 13] = w1;      // od[po + k] = w[2(n-k)+1]
        return acc + 0.5f * od[po + 12];    // the centre tap: w[2(n-12)+1] = w[2n-23]
    }
};

// ---- small filters ---------------------------------------------------------------------------------------------
struct OnePole
{
    float a = 1.0f, z = 0.0f;
    void set(float fc, float fs) { a = 1.0f - std::exp(-2.0f * kPi * clampf(fc, 1.0f, 0.45f * fs) / fs); }
    float lp(float x) { z += a * (x - z); return z; }
    float hp(float x) { z += a * (x - z); return x - z; }
};

struct BandPass                            // TPT state-variable band-pass, unity gain at the centre
{
    float a1 = 0, a2 = 0, a3 = 0, k = 1, ic1 = 0, ic2 = 0;
    void set(float f0, float q, float fs)
    {
        const float g = std::tan(kPi * clampf(f0, 10.0f, 0.4f * fs) / fs);
        k = 1.0f / q;
        a1 = 1.0f / (1.0f + g * (g + k)); a2 = g * a1; a3 = g * a2;
    }
    float run(float v0)
    {
        const float v3 = v0 - ic2;
        const float v1 = a1 * ic1 + a2 * v3;
        const float v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0f * v1 - ic1; ic2 = 2.0f * v2 - ic2;
        return k * v1;
    }
};

// ---- the transistor stage curve -----------------------------------------------------------------------------------
// Collector current for a base drive z, saturating at I. Germanium: soft knee and leakage below cut-off.
// Silicon: no leakage, harder knee.
// Germanium has a soft, square-law knee round cut-off (width kKnee): small signals near the bias point come out with a
// strong 2nd harmonic (the "octave" of a starved fuzz); below it only the leakage is left.
constexpr float kKnee = 0.12f;
inline float geCurve(float z, float I, float leak)
{
    float t;
    if (z <= -kKnee) return leak * (z + kKnee);
    if (z < kKnee) t = (z + kKnee) * (z + kKnee) * (0.25f / kKnee);
    else t = z;
    return t * I / (I + t);
}
inline float siCurve(float z, float I)
{
    if (z <= 0.0f) return 0.0f;
    const float r = z / I;
    return z / std::sqrt(1.0f + r * r);
}
inline float geSlope(float b, float I)
{
    const float knee = b < kKnee ? (b + kKnee) * (0.5f / kKnee) : 1.0f;
    const float t0 = b < kKnee ? (b + kKnee) * (b + kKnee) * (0.25f / kKnee) : b;
    const float t = I / (I + t0);
    return knee * t * t;
}
inline float siSlope(float b, float I) { const float r = std::max(b, 0.0f) / I; const float q = 1.0f / (1.0f + r * r); return q * std::sqrt(q); }

// ---- settings: plain parameter values, pots 0..1 ---------------------------------------------------------------
struct Settings
{
    float vol = 0.3f, gate = 0.5f, comp = 0.5f, drive = 0.5f, stab = 1.0f;
    bool on = true;
    float inputDb = 0.0f;
    int subs = 4;                           // 0..8 (1..9 on the panel)
    float tone = 1.0f, mix = 1.0f;
    bool bend = false;
    float bBattery = 0, bHot = 0, bBigCap = 0, bXTalk = 0, bFinger = 0, bScratch = 0;
    int bPair = 0;                          // 0 Ge, 1 Si, 2 Ge+Si
};

constexpr float kCal = 0.433f;                // Vol 10:00 on a typical fuzz ~= the bypassed level (measured, DESIGN.md)
inline float volGain(float vol) { return vol <= 0.0f ? 0.0f : kCal * std::pow(vol / 0.3f, 1.5f); }
inline float toneHz(float tone) { return 350.0f * std::pow(2.0f, tone * 5.8f); }
inline bool toneOpen(float tone) { return tone >= 0.995f; }

// Squeal pitch (Hz) of the feedback band-pass: STAB sets the range, the others nudge it (the maker: all of them "set the
// feedback pitch"). mism = per-channel part tolerance.
inline float squealHz(const Settings& s, float mism = 1.0f)
{
    const float oct = 5.8f * clampf(s.stab / 0.92f, 0.0f, 1.0f) + 0.9f * (s.gate - 0.5f) - 0.6f * (s.drive - 0.5f)
                    + 0.35f * (s.comp - 0.5f) + 0.12f * (float)(s.subs - 4);
    return clampf(45.0f * std::pow(2.0f, oct) * mism, 30.0f, 6000.0f);
}

// Loop gain of the feedback path at small signal, open gate: past 1 the circuit oscillates on its own.
inline float loopGain(const Settings& s)
{
    const float pinch = smoothstep(0.88f, 1.0f, s.comp);
    return clampf(0.25f + 2.8f * (1.0f - s.stab) + 0.35f * (1.0f - s.gate) + 0.2f * s.drive - 1.0f * pinch, 0.0f, 3.2f);
}

// ---- one channel of the circuit ---------------------------------------------------------------------------------
struct Mismatch { float a1 = 1.0f, f = 1.0f, bias = 0.0f; uint32_t seed = 1u; };

struct Circuit
{
    // derived, per control step
    float A1 = 1, A2 = 1, b1 = 0, b2 = 0, I1 = 1, I2 = 1, kc = 0, envAtk = 0, envRel = 0, kfb = 0, sagK = 0, pinch = 0;
    float leak = 0.03f, noiseAmp = 1.5e-5f;
    int pair = 0;                           // Q2: 0 germanium, 1 silicon
    bool q1si = false;                      // Q1 silicon (Pair = Si)
    // state
    Upsampler up; Downsampler down;
    OnePole hpIn, lp1, hp2, lpPinch, lp2, hp3, toneLp;
    BandPass bp;
    float fb = 0, env1 = 0, env2 = 0, y = 0;
    Rng noise{ 1u };
    // bend state
    float envBatt = 0, drift = 0, driftTgt = 0, humPh = 0, humInc = 0, hum = 0, xIn = 0;
    int driftCnt = 0;

    void reset(uint32_t seed)
    {
        up.reset(); down.reset();
        hpIn.z = lp1.z = hp2.z = lpPinch.z = lp2.z = hp3.z = toneLp.z = 0.0f;
        bp.ic1 = bp.ic2 = 0.0f;
        fb = env1 = env2 = y = 0.0f;
        noise = Rng(seed);
        envBatt = drift = driftTgt = humPh = hum = xIn = 0.0f; driftCnt = 0;
    }

    // one oversampled sample of the circuit
    inline float step(float v)
    {
        v += kfb * fb + noiseAmp * noise.next() + xIn + hum;
        // Q1
        const float b = b1 - kc * env1;
        const float u1 = A1 * v;
        float s1 = q1si ? siCurve(u1 + b, I1) - siCurve(b, I1) : geCurve(u1 + b, I1, leak) - geCurve(b, I1, leak);
        env1 += (s1 > env1 ? envAtk : envRel) * (s1 - env1);
        s1 = lp1.lp(s1);
        s1 = hp2.hp(s1);
        s1 -= pinch * lpPinch.lp(s1);
        // Q2 (the supply sags with its own output when STAB is low)
        const float I2e = I2 / (1.0f + sagK * env2);
        const float u2 = A2 * s1 + b2;
        float s2 = pair == 0 ? geCurve(u2, I2e, leak) - geCurve(b2, I2e, leak) : siCurve(u2, I2e) - siCurve(b2, I2e);
        const float a2 = s2 < 0.0f ? -s2 : s2;
        env2 += (a2 > env2 ? 0.02f : 0.0004f) * (a2 - env2);
        s2 = lp2.lp(s2);
        y = hp3.hp(s2);
        fb = bp.run(y);
        return y;
    }
};

class Engine
{
public:
    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? fs : 48000.0f;
        fsOs_ = 2.0f * fs_;
        reset();
    }

    void reset()
    {
        for (int c = 0; c < 2; ++c) ch_[c].reset(mis_[c].seed);
        bendRng_ = Rng(0x5C1A11E5u);
        std::fill(dry_[0], dry_[0] + kDry, 0.0f); std::fill(dry_[1], dry_[1] + kDry, 0.0f);
        dryPos_ = 0;
        cur_ = tgt_;
        first_ = true;
        ctl_ = 0;
        scratchLeft_ = 0; scratchGain_ = 1.0f; scratchCur_ = 1.0f;
        onGain_ = tgt_.on ? 1.0f : 0.0f;
        volCur_ = volGain(tgt_.vol);
        bad_ = false;
        update();
    }

    void set(const Settings& s) { tgt_ = s; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        if (bad_) reset();
        const float* in[2] = { inL, inR };
        float* out[2] = { outL, outR };
        const float inG = std::pow(10.0f, clampf(tgt_.inputDb, -24.0f, 12.0f) / 20.0f);
        const float volT = volGain(tgt_.vol);
        const float onT = tgt_.on ? 1.0f : 0.0f;
        const float onStep = 1.0f / (0.005f * fs_);
        const float volA = 1.0f - std::exp(-1.0f / (0.015f * fs_));
        const float mix = clampf(tgt_.mix, 0.0f, 1.0f);
        const bool toneOn = !toneOpen(cur_.tone);

        for (int i = 0; i < n; ++i)
        {
            if (ctl_ <= 0) { smoothSettings(); update(); ctl_ = kCtl; }
            --ctl_;
            volCur_ += volA * (volT - volCur_);
            if (onGain_ != onT) onGain_ = onT > onGain_ ? std::min(onT, onGain_ + onStep) : std::max(onT, onGain_ - onStep);

            float wet[2];
            for (int c = 0; c < 2; ++c)
            {
                Circuit& k = ch_[c];
                const float x = k.hpIn.hp(in[c][i] * inG);
                float u0, u1;
                k.up.push(x, u0, u1);
                const float w0 = k.step(u0);
                const float w1 = k.step(u1);
                float y = k.down.push(w0, w1);
                const float t = k.toneLp.lp(y);     // runs always, so switching TONE in does not click
                if (toneOn) y = t;
                wet[c] = y;
            }
            if (cur_.bend && tgt_.bXTalk > 0.0f)
            {
                // X-TALK: each channel's output leaks into the other's feedback node (read on the next sample)
                const float xt = 0.35f * tgt_.bXTalk * ch_[0].kfb;
                const float xt1 = 0.35f * tgt_.bXTalk * ch_[1].kfb;
                ch_[0].xIn = xt1 * ch_[1].fb;
                ch_[1].xIn = xt * ch_[0].fb;
            }
            const float g = volCur_ * makeup_ * (cur_.bend ? scratchCur_ : 1.0f);
            for (int c = 0; c < 2; ++c)
            {
                float y = limit(wet[c] * g);
                const float d = dry_[c][dryPos_];
                dry_[c][dryPos_] = in[c][i];
                const float fx = mix * y + (1.0f - mix) * d;
                out[c][i] = onGain_ >= 1.0f ? fx : (onGain_ <= 0.0f ? in[c][i] : onGain_ * fx + (1.0f - onGain_) * in[c][i]);
            }
            dryPos_ = dryPos_ + 1 == kDry ? 0 : dryPos_ + 1;
        }
        // a NaN or a runaway anywhere resets the circuit at the start of the next block (no allocation)
        for (int c = 0; c < 2; ++c)
            if (!std::isfinite(ch_[c].y) || !std::isfinite(ch_[c].fb) || !std::isfinite(ch_[c].env1) || std::fabs(ch_[c].fb) > 100.0f) bad_ = true;
        if (bad_)
            for (int c = 0; c < 2; ++c)
                for (int i = 0; i < n; ++i) if (!std::isfinite(out[c][i])) out[c][i] = 0.0f;
    }

    // for tests and the skin's readouts
    float squealHzNow(int c = 0) const { return squealHz(cur_, mis_[c].f) * (cur_.bend ? bendPitch_[c] : 1.0f); }
    float loopGainNow() const { return loopGain(cur_); }
    float fs() const { return fs_; }

private:
    static constexpr int kCtl = 16;                 // control step (base-rate samples)
    static constexpr int kDry = kLatency;

    static float limit(float y)                     // soft limiter above -2 dBFS, never past 0.92 (house peak rule)
    {
        const float t = 0.80f, c = 0.92f;
        const float a = y < 0.0f ? -y : y;
        if (a <= t) return y;
        const float q = (a - t) / (c - t);
        const float o = t + (c - t) * q / (1.0f + q);
        return y < 0.0f ? -o : o;
    }

    void smoothSettings()
    {
        if (first_) { cur_ = tgt_; first_ = false; return; }
        const float a = 1.0f - std::exp(-(float)kCtl / (0.025f * fs_));
        auto sm = [&](float& c, float t) { c += a * (t - c); if (std::fabs(t - c) < 1e-5f) c = t; };
        sm(cur_.gate, tgt_.gate); sm(cur_.comp, tgt_.comp); sm(cur_.drive, tgt_.drive); sm(cur_.stab, tgt_.stab);
        sm(cur_.tone, tgt_.tone);
        cur_.vol = tgt_.vol; cur_.inputDb = tgt_.inputDb; cur_.subs = tgt_.subs; cur_.mix = tgt_.mix; cur_.on = tgt_.on;
        cur_.bend = tgt_.bend;
        cur_.bBattery = tgt_.bBattery; cur_.bHot = tgt_.bHot; cur_.bBigCap = tgt_.bBigCap; cur_.bXTalk = tgt_.bXTalk;
        cur_.bFinger = tgt_.bFinger; cur_.bScratch = tgt_.bScratch; cur_.bPair = tgt_.bPair;
    }

    // derive every coefficient from the (smoothed) settings: once per control step
    void update()
    {
        const Settings& s = cur_;
        const bool bend = s.bend;
        const float st = clampf(s.stab, 0.0f, 1.0f), g = clampf(s.gate, 0.0f, 1.0f), c = clampf(s.comp, 0.0f, 1.0f);
        const float d = clampf(s.drive, 0.0f, 1.0f);
        const float si = (float)std::clamp(s.subs, 0, 8);
        const float pinch = smoothstep(0.88f, 1.0f, c);
        const float starve = std::max(0.0f, 0.78f - st);
        float sup = 0.32f + 0.68f * std::pow(st, 0.6f);
        makeup_ = (1.0f + 6.0f * pinch) / sup;                         // starved / pinched circuits are quieter: Vol keeps its place
        if (bend && s.bBattery > 0.0f) sup *= 1.0f - 0.5f * s.bBattery;
        const float b0 = 0.55f * sup;
        const float b1open = b0 - 0.4f * starve - 0.35f * pinch;        // the bias without the GATE's pull
        const float b1 = b1open - 0.75f * g - 0.35f * g * g * g * g;    // the GATE: a dead zone that grows fast past 2:00
        const float A1 = 7.0f * (1.0f - 0.5f * c) * (1.0f - 0.3f * pinch);
        const float A2 = (1.2f + 40.0f * d * d) * (1.0f - pinch) + 1.5f * pinch;   // pinched: DRIVE stops working
        const float b2 = sup * (0.25f + 0.45f * c) - 0.25f * starve;   // Q2's bias follows COMP: low = closer to cut-off
        const float I1 = 1.3f * sup, I2 = 1.0f * sup;
        float Lt = loopGain(s);
        float leak = 0.03f;
        int pair = 0;
        if (bend)
        {
            leak += 0.3f * s.bHot;
            Lt = clampf(Lt + 0.4f * s.bHot, 0.0f, 3.4f);
            pair = std::clamp(s.bPair, 0, 2);
            // SCRATCH: the wiper lifts at random (a control-rate event, own generator)
            if (s.bScratch > 0.0f)
            {
                if (scratchLeft_ > 0) --scratchLeft_;
                else if (bendRng_.uni() < 0.004f * s.bScratch)
                {
                    scratchLeft_ = 1 + (int)(bendRng_.uni() * 120.0f * s.bScratch);
                    scratchGain_ = bendRng_.uni() < 0.5f ? 0.0f : 0.15f + 1.0f * bendRng_.uni();
                }
                const float tgt = scratchLeft_ > 0 ? scratchGain_ : 1.0f;
                scratchCur_ += 0.7f * (tgt - scratchCur_);
            }
            else scratchCur_ = 1.0f;
        }
        // the loop gain is set at the open-gate bias, so GATE (and starving) can still choke the squeal
        const float sl1 = pair == 1 ? siSlope(std::max(b1open, 0.05f), I1) : geSlope(std::max(b1open, 0.05f), I1);
        const float sl2 = pair == 0 ? geSlope(std::max(b2, 0.05f), I2) : siSlope(std::max(b2, 0.05f), I2);
        const float Gss = A1 * sl1 * A2 * sl2;
        const float kfb = Lt / std::max(Gss, 0.05f);
        const float fcIn = 22.0f * std::pow(2.0f, si * 0.55f);
        const float fc2 = 20.0f * std::pow(2.0f, si * 0.3f);
        const float atk = 1.0f - std::exp(-1.0f / (0.0006f * fsOs_));
        const float rel = 1.0f - std::exp(-1.0f / ((0.015f + 0.2f * c) * fsOs_));

        for (int k = 0; k < 2; ++k)
        {
            Circuit& ck = ch_[k];
            const Mismatch& m = mis_[k];
            float f0 = squealHz(s, m.f);
            float bshift = m.bias;
            if (bend)
            {
                if (s.bHot > 0.0f)
                {
                    if (--ck.driftCnt <= 0) { ck.driftCnt = (int)(0.3f * fs_ / kCtl); ck.driftTgt = bendRng_.next(); }
                    ck.drift += 0.02f * (ck.driftTgt - ck.drift);
                    bshift += 0.22f * s.bHot * ck.drift;
                    f0 *= std::pow(2.0f, 0.6f * s.bHot * ck.drift);
                }
                if (s.bBigCap > 0.0f) f0 *= std::pow(2.0f, -3.2f * s.bBigCap);
                if (s.bFinger > 0.0f)
                {
                    f0 *= std::pow(2.0f, -0.8f * s.bFinger);
                    ck.humInc = 2.0f * kPi * 50.0f / fsOs_;
                }
                if (s.bBattery > 0.0f) bshift -= 0.35f * s.bBattery * ck.envBatt;
                f0 = clampf(f0, 20.0f, 6000.0f);
                bendPitch_[k] = f0 / squealHz(s, m.f);
            }
            ck.A1 = A1 * m.a1; ck.A2 = A2; ck.b1 = b1 + bshift; ck.b2 = b2; ck.I1 = I1; ck.I2 = I2;
            ck.kc = 0.1f + 0.8f * c; ck.envAtk = atk; ck.envRel = rel;
            ck.kfb = kfb / m.a1; ck.sagK = 3.0f * starve; ck.pinch = pinch; ck.leak = leak;
            ck.pair = pair == 0 ? 0 : 1; ck.q1si = pair == 1;
            if (bend && s.bBattery > 0.0f) ck.sagK += 4.0f * s.bBattery;
            ck.bp.set(f0, 3.0f, fsOs_);
            ck.hpIn.set(fcIn, fs_);
            ck.lp1.set(9000.0f, fsOs_);
            ck.hp2.set(fc2, fsOs_);
            ck.lpPinch.set(900.0f, fsOs_);
            ck.lp2.set(7000.0f, fsOs_);
            ck.hp3.set(12.0f, fsOs_);
            ck.toneLp.set(toneHz(s.tone), fs_);
            if (bend)
            {
                // battery: its own slow envelope (fast drop, ~0.4 s recovery), followed at control rate
                const float e = std::fabs(ck.y);
                ck.envBatt += (e > ck.envBatt ? 0.3f : (1.0f - std::exp(-(float)kCtl / (0.4f * fs_)))) * (e - ck.envBatt);
                if (s.bFinger > 0.0f)
                {
                    ck.humPh += ck.humInc * 2.0f * kCtl;
                    if (ck.humPh > 2.0f * kPi) ck.humPh -= 2.0f * kPi;
                    ck.hum = 0.03f * s.bFinger * (std::sin(ck.humPh) + 0.3f * std::sin(3.0f * ck.humPh));
                }
                else ck.hum = 0.0f;
                if (s.bXTalk <= 0.0f) ck.xIn = 0.0f;
            }
            else { ck.hum = 0.0f; ck.xIn = 0.0f; }
        }
    }

    float fs_ = 48000.0f, fsOs_ = 96000.0f;
    Settings tgt_, cur_;
    bool first_ = true, bad_ = false;
    int ctl_ = 0;
    Circuit ch_[2];
    Mismatch mis_[2] = { { 1.0f, 1.0f, 0.0f, 0x1234567u }, { 1.035f, 1.025f, 0.01f, 0x7654321u } };
    float dry_[2][kDry] = {};
    int dryPos_ = 0;
    float onGain_ = 1.0f, volCur_ = 0.0f, makeup_ = 1.0f;
    Rng bendRng_{ 0x5C1A11E5u };
    int scratchLeft_ = 0;
    float scratchGain_ = 1.0f, scratchCur_ = 1.0f;
    float bendPitch_[2] = { 1.0f, 1.0f };
};

}  // namespace sqz
