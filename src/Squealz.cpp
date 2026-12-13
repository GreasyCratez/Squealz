// Squealz.cpp - Squealz: a gated, sputtering, self-oscillating germanium fuzz for standalone MPCs, modelled on the
// Fuzz Factory pedal (five bias controls: Vol, Gate, Comp, Drive, Stab).
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/squealz_engine.h (signal flow at its top), the parameter list in src/squealz_params.h, the
// defaults / settings map / factory programs in src/squealz_map.h (all shared with tests/dsp_test.cpp). This file
// declares the parameters, feeds the engine and formats the values (the pots in o'clock, as the maker's sheet gives
// its example settings).
//
// Threads: the MoodRing 0.1.3 way. Squealz never calls the host, never writes its own parameters and starts no
// threads. prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a
// flag and the engine is reset at the start of the next block, on the audio thread.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "squealz_engine.h"
#include "squealz_map.h"
#include "squealz_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace sq;

class Squealz : public mpc::Plugin
{
public:
    Squealz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto pot = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 100.0f, kDef[idx], "", 1)); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        pot("vol", "Vol", kVol);                 // output level
        // the pedal face: the maker calls them operating levels and biases of the two transistors, not tone controls
        pot("gate", "Gate", kGate);              // clockwise: a bias dead zone that cuts hiss, squeal and the end of a note
        pot("comp", "Comp", kComp);              // anticlockwise attack, clockwise squash; fully clockwise pinches
        pot("drive", "Drive", kDrive);           // Q2 gain; dead when Comp is fully clockwise
        pot("stab", "Stab", kStab);              // the supply: fully clockwise is stable, lower starves it and it squeals
        sw("on", "On", kOn);                     // the footswitch (true bypass)
        // ours: the outboard column
        addParam(floatParam("input", "Input", -24.0f, 12.0f, kDef[kInput], "dB", 1));   // line-level trim into the circuit
        addParam(choiceParam("subs", "Subs", { "1 Fat", "2", "3", "4", "5 Stock", "6", "7", "8", "9 Thin" }, (int)kDef[kSubs]));
        pot("tone", "Tone", kTone);              // passive low-pass, 100 = Open (out of circuit)
        pot("mix", "Mix", kMix);                 // dry blend
        // BENT page: bends on the circuit board. Plugin-only; inert while Bend is down (stock circuit bit for bit).
        pot("b_battery", "Battery", kBBattery);  // a dying 9 V cell: sags and chokes on every note
        pot("b_hot", "Hot Ge", kBHot);           // a hot, leaky transistor: bias and squeal pitch drift
        pot("b_bigcap", "Big Cap", kBBigCap);    // a bigger cap in the feedback network: the squeal drops octaves
        pot("b_xtalk", "X-Talk", kBXTalk);       // a wire between the two channels' feedback nodes
        pot("b_finger", "Finger", kBFinger);     // a finger on Q1's base: hum, the squeal pulled down
        pot("b_scratch", "Scratch", kBScratch);  // a scratchy pot: crackles and drop-outs
        addParam(choiceParam("b_pair", "Pair", { "Ge", "Si", "Ge+Si" }, 0));   // the transistors
        addParam(boolParam("b_bend", "Bend", false));                           // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Squealz: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { engine_.prepare((float)newFs); resetPending_.store(true); }
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = param(i).toPlain(getNormalised(i));
        engine_.set(toSettings(v));
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();

        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, ctx.numFrames);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        switch (index)
        {
            case kVol: case kGate: case kComp: case kDrive: case kStab:
            {
                // o'clock: 7:00 = 0, one hour = 10, 5:00 = 100 (the maker's example settings dial in directly)
                const int mins = (int)std::lround(std::clamp(v, 0.0f, 100.0f) * 6.0f);   // minutes past 7:00
                int h = 7 + mins / 60;
                const int m = mins % 60;
                if (h > 12) h -= 12;
                std::snprintf(buf, sizeof buf, "%d:%02d", h, m);
                out = buf; return true;
            }
            case kInput:
                std::snprintf(buf, sizeof buf, "%+.1f dB", (double)v); out = buf; return true;
            case kTone:
            {
                if (sqz::toneOpen(v / 100.0f)) { out = "Open"; return true; }
                const float f = sqz::toneHz(v / 100.0f);
                if (f >= 1000.0f) std::snprintf(buf, sizeof buf, "%.1f kHz", (double)f * 0.001); else std::snprintf(buf, sizeof buf, "%.0f Hz", (double)f);
                out = buf; return true;
            }
            case kMix:
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v)); out = buf; return true;
            case kBBattery: case kBHot: case kBBigCap: case kBXTalk: case kBFinger: case kBScratch:
                if (v < 0.5f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v)); out = buf; return true;
            default: break;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Squealz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('S', 'q', 'l', 'z');   // == "uid" in plugin.json
        i.version = 1020;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    sqz::Engine engine_;
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Squealz)
