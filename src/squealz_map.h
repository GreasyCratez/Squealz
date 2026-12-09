// squealz_map.h - parameter defaults, plain values -> engine Settings, and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.
// Pots are 0..100 (7:00 = 0, 12:00 = 50, 5:00 = 100: one hour = 10). Input in dB, Subs = index 0..8 (panel 1..9).

#pragma once

#include "squealz_engine.h"
#include "squealz_params.h"

#include <algorithm>
#include <cmath>
#include <initializer_list>

namespace sq {

// o'clock helper for programs: hours on the dial (7.0 .. 17.0) -> 0..100
constexpr float oc(float h) { return (h - 7.0f) * 10.0f; }

constexpr float kDef[kNumParams] = {
    30,                          // Vol 10:00 (every example setting of the maker's sheet uses it)
    50, 50, 50, 100,             // Gate, Comp, Drive at noon, Stab fully clockwise (its normal place)
    1,                           // On
    0, 4, 100, 100,              // Input 0 dB, Subs 5 (stock), Tone Open, Mix 100 %
    0, 0, 0, 0, 0, 0, 0, 0,      // BENT
};

inline sqz::Settings toSettings(const float* v)
{
    auto pot = [&](int k) { return std::clamp(v[k] / 100.0f, 0.0f, 1.0f); };
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    sqz::Settings s;
    s.vol = pot(kVol); s.gate = pot(kGate); s.comp = pot(kComp); s.drive = pot(kDrive); s.stab = pot(kStab);
    s.on = v[kOn] >= 0.5f;
    s.inputDb = v[kInput];
    s.subs = std::clamp(i(kSubs), 0, 8);
    s.tone = pot(kTone); s.mix = pot(kMix);
    s.bend = v[kBend] >= 0.5f;
    s.bBattery = pot(kBBattery); s.bHot = pot(kBHot); s.bBigCap = pot(kBBigCap); s.bXTalk = pot(kBXTalk);
    s.bFinger = pot(kBFinger); s.bScratch = pot(kBScratch); s.bPair = std::clamp(i(kBPair), 0, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; bool squeals; std::initializer_list<KV> kv; };

// The first five after Init are the example settings on the maker's instruction sheet (o'clock values), with our
// names; Vol is then trimmed per program so every one sits near the bypassed level (tests/dsp_test.cpp, level check).
// "squeals" = the program oscillates with no input, on purpose (the silence test expects sound there).
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", false, {} },
        { "Hi Squeeze", false, { { kVol, 27 }, { kGate, oc(15) }, { kComp, oc(9) }, { kDrive, oc(17) }, { kStab, oc(17) } } },
        { "Velcro", false, { { kVol, 52 }, { kGate, oc(7) }, { kComp, oc(17) }, { kDrive, oc(17) }, { kStab, oc(14) } } },
        { "Octave Ghost", false, { { kVol, 69 }, { kGate, oc(14.5f) }, { kComp, oc(7) }, { kDrive, oc(7) }, { kStab, oc(17) } } },
        { "Smooth", false, { { kVol, 22 }, { kGate, oc(7) }, { kComp, oc(15) }, { kDrive, oc(17) }, { kStab, oc(17) } } },
        { "Radio", true, { { kVol, 28.5 }, { kGate, oc(7) }, { kComp, oc(10) }, { kDrive, oc(12) }, { kStab, oc(15) } } },
        { "Sub Fuzz Bass", false, { { kVol, 22 }, { kGate, oc(10) }, { kComp, oc(11) }, { kDrive, oc(15) }, { kSubs, 0 }, { kTone, 45 } } },
        { "Drum Bus Crunch", false, { { kVol, oc(10) }, { kGate, oc(9) }, { kComp, oc(13) }, { kDrive, oc(11) }, { kInput, -9 }, { kMix, 40 } } },
        { "Whistle Drone", true, { { kVol, oc(9.5f) }, { kGate, oc(7) }, { kComp, oc(10) }, { kDrive, oc(14) }, { kStab, oc(12.5f) }, { kTone, 70 } } },
        { "Starved", false, { { kVol, oc(10.5f) }, { kGate, oc(15) }, { kComp, oc(12) }, { kDrive, oc(14) }, { kStab, oc(13.2f) } } },
        { "Choke", false, { { kVol, 26.5 }, { kGate, oc(16) }, { kComp, oc(8) }, { kDrive, oc(17) }, { kStab, oc(17) }, { kSubs, 3 } } },
        { "Bent: Dying Battery", false, { { kVol, 35 }, { kBend, 1 }, { kBBattery, 70 }, { kGate, oc(10) }, { kDrive, oc(15) } } },
        { "Bent: Hot Germanium", true, { { kVol, 15 }, { kBend, 1 }, { kBHot, 80 }, { kGate, oc(8) }, { kStab, oc(15.5f) }, { kDrive, oc(13) } } },
        { "Bent: Cross-Talk Choir", true, { { kBend, 1 }, { kBXTalk, 70 }, { kGate, oc(7) }, { kStab, oc(14.5f) }, { kDrive, oc(12) }, { kVol, oc(9.5f) } } },
        { "Bent: Silicon Scream", true, { { kVol, 22 }, { kBend, 1 }, { kBPair, 1 }, { kBBigCap, 55 }, { kGate, oc(7) }, { kStab, oc(15) }, { kDrive, oc(15) } } },
        { "Bent: Scratchy Pot", false, { { kVol, 22.5 }, { kBend, 1 }, { kBScratch, 75 }, { kBPair, 2 }, { kGate, oc(11) }, { kDrive, oc(16) } } },
    };
    return p;
}

}  // namespace sq
