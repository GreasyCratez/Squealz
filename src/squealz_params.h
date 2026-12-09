// squealz_params.h - Squealz parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX map depend
// on it). Only ever append.
//
// The five face pots (Vol, Gate, Comp, Drive, Stab) and Tone / Mix hold 0..100, shown on the MPC in o'clock
// (7:00 = 0, every hour 10 %, 12:00 = 50, 5:00 = 100), so the maker's example settings dial straight in.

#pragma once

namespace sq {

enum P
{
    kVol,                                   // output level (the host nudges parameter 0 on load: harmless)
    // --- the pedal face, in the order the pedal prints it ---------------------------------------------------------
    kGate, kComp, kDrive, kStab,
    kOn,                                    // the footswitch (true bypass)
    // --- ours (the outboard column) -------------------------------------------------------------------------------
    kInput,                                 // line-level trim in front of the circuit, dB
    kSubs,                                  // 9-way voicing: 1 fat / sub ... 5 stock ... 9 thin / reedy
    kTone,                                  // passive low-pass after the circuit, 100 = Open (out of circuit)
    kMix,                                   // dry blend
    // --- BENT page (appended): bends on the circuit board, all inert while Bend is down -----------------------------
    kBBattery, kBHot, kBBigCap, kBXTalk, kBFinger, kBScratch, kBPair, kBend,
    kNumParams
};

}  // namespace sq
