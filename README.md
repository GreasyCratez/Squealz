# Squealz

![Squealz](docs/screenshots/squealz.png)

A gated, sputtering germanium fuzz for Akai MPC standalones that squeals and oscillates on its own. Five controls set
the bias of two transistors and fight each other: lower **Stab** and it whistles, growls or drones with no input at
all; turn up **Gate** and it chokes; push **Comp** all the way and the tone pinches and Drive stops working, just like
the pedal. Modelled on the **Fuzz Factory** pedal (a GreasyCratez recreation: our own code, no brand, logo or text of
the original anywhere in the plugin). Plus a 9-way Subs voicing, a Tone control, Mix, and a circuit-bent BENT page.

- uid `Sqlz`, version 0.2.0, effect (stereo in / stereo out), BENT rev GC-49 (mauve board, a squealing piglet in the copper).
- Needs MPC OS 3.10.1 or later, with External plugins enabled on the MPC (Preferences > Enhancements (Beta) > Enable
  Enhancements and External Plugin Support).
- Also runs on the **MPC Sample** as Knob FX (firmware v1.4.0 or later; MIDI Config > Dev Enhancements (Beta), then
  Custom Plug-In Support), installed from the MPC Sample's microSD card in SD Card Access mode.

## Install

Copy the folder `GreasyCratez - VST - Squealz` (from `build/` after building, or from the release zip) into a folder
named `VST2 Plugins` at the top of a drive the MPC can see, then load **Squealz** as an insert effect.

## Controls

The pedal face (o'clock values, 7:00 = fully left, 5:00 = fully right, as the maker's sheet gives its settings):

| Control | What it does |
|---|---|
| **Vol** | Output level. |
| **Gate** | Clockwise pulls Q1's bias into cut-off: hiss, squeal and the end of each note fall away. It also tunes the squeal. |
| **Comp** | Left = more attack; right = softer, more squashed; fully right "pinches" the tone thin and nasal and Drive stops working. |
| **Drive** | The second transistor's gain: more fuzz, and a lower, thicker squeal. |
| **Stab** | The supply. Keep it fully right for a stable fuzz. Below about 4:00 it starts to squeal by itself (high whistle), and the lower you go the lower the squeal (down to a growl). Below 2:00 the fuzz turns soft and squishy. |
| **On** | The footswitch (true bypass). Tap the footswitch or the red LED. |

Ours, on the outboard column (the real pedal does not have these):

| Control | What it does |
|---|---|
| **Input** | Trim into the circuit, -24 .. +12 dB. The MPC runs at line level: turn it down for a cleaner, more open fuzz. |
| **Subs** | 9-way voicing, Fuzz Factory 7-style: 1 = fat and subby, 5 = stock, 9 = thin and reedy. Also moves the squeal range. |
| **Tone** | A passive low-pass after the circuit (350 Hz .. 19.5 kHz). Fully right = Open (out of circuit). |
| **Mix** | Dry blend, for drums and bass. |

## Pages and Q-Links (MPC Key 61 and other 4-knob MPCs)

Two pages: **PEDAL** (the face plus our outboard column) and **BENT**. The Q-Links run in vertical columns, read top to
bottom; touch a control to bring its column to the knobs.

| Column (Q-Links) | PEDAL | BENT |
|---|---|---|
| 1 (13, 9, 5, 1) | Vol, Drive (the left strip) | Battery, Hot Ge, Big Cap, X-Talk |
| 2 (14, 10, 6, 2) | Comp, On (the centre strip) | Finger, Scratch, Pair, Bend |
| 3 (15, 11, 7, 3) | Gate, Stab (the right strip) | - |
| 4 (16, 12, 8, 4) | Input, Subs, Tone, Mix (ours) | - |

Program Mode Q-Links: Gate, Comp, Drive, Stab together on the first column; then Vol, Subs, Tone, Mix; then Input, On.

## Programs (16)

| # | Name | What it is |
|---|---|---|
| 0 | Init | All at noon, Stab fully right: a gritty, slightly gated fuzz at bypass level. |
| 1 | Hi Squeeze | The sheet's high-compression setting: Gate 3:00, Comp 9:00, Drive and Stab full. |
| 2 | Velcro | The sheet's gated sputter: Comp pinched, Stab 2:00. Notes break up as they decay. |
| 3 | Octave Ghost | Gate 2:30, Comp and Drive down: a clean-ish fuzz with a strong octave-up. |
| 4 | Smooth | Gate open, Comp 3:00, Drive full: thick and even. |
| 5 | Radio | Stab at 3:00: it whistles by itself and the notes ring through the whistle. |
| 6 | Sub Fuzz Bass | Subs 1, Tone down: a fat, round bass fuzz. |
| 7 | Drum Bus Crunch | Input -9 dB, Mix 40 %: grit on a drum bus. |
| 8 | Whistle Drone | Stab at 12:30: a low drone that plays with no input; play into it. |
| 9 | Starved | Stab 1:12, Gate up: soft, squishy, gated. |
| 10 | Choke | Gate 4:00: hard-gated stabs. |
| 11 | Bent: Dying Battery | The battery sags on every hit. |
| 12 | Bent: Hot Germanium | A cooked transistor: the squeal and the bias drift. (Squeals.) |
| 13 | Bent: Cross-Talk Choir | The two channels' squeals pull on each other. (Squeals.) |
| 14 | Bent: Silicon Scream | Silicon transistors and a big feedback cap: a growl. (Squeals.) |
| 15 | Bent: Scratchy Pot | Ge+Si pair, a gritty volume pot that drops out. |

Radio, Whistle Drone and the three "(Squeals.)" programs make sound with no input. That is the pedal: use the On
footswitch, or turn Stab up, to stop it.

## MPC Sample (Knob FX)

| Knob | SHIFT + knob |
|---|---|
| 1: Gate (param 1) | Stab (param 4) |
| 2: Comp (param 2) | Subs (param 7) |
| 3: Drive (param 3) | Mix (param 9) |

Everything else stays at Init's values: On, Vol 10:00, Input 0 dB, Tone Open, Bend off. Init is a working, engaged fuzz
that does not squeal; turn SHIFT + knob 1 (Stab) down to make it squeal.

## How it works, and what is measured

A behavioural model of the two-transistor circuit at 2x oversampling: germanium curves with leakage and a soft
square-law knee, a supply that Stab starves (and that sags), a gate that is a bias dead zone, a Comp that shifts the
bias with the signal, and a real feedback loop (output -> resonant band-pass -> Q1) whose gain rises as Stab comes down.
Past a loop gain of one it oscillates by itself, at a pitch Stab, Gate, Drive, Comp and Subs all move. Full signal flow
and the measurement tables: `docs/DESIGN.md`. Highlights (tests/dsp_test.cpp):

- Squeal with no input, Gate open: none at Stab 5:00 and 4:00; 1.0 kHz at 3:00, 658 Hz at 2:00, 285 Hz at 12:00,
  84 Hz at 9:00. Gate fully right chokes it (-115 dBFS).
- Drive moves the level by 13 dB at Comp 11:00 and by 0.0 dB at Comp 5:00.
- Octave Ghost's 2nd harmonic: -6 to -10 dB against the fundamental (Smooth: -19 to -31 dB).
- Level against bypass (house level check): Init 0.0 dB; every program within -3.9 .. +3.5 dB.
- Bend off is bit-identical to the stock circuit; 30 s of random settings every block stays finite and under full scale.

## CPU and memory

1.2 % of one core on the PC (one instance, stereo, 48 kHz, bends on). The MPC's figure is not measured yet; the design
target is a few percent of one core. Memory: a few kilobytes per instance (no buffers beyond the oversampler and a
23-sample dry delay). Latency: 23 samples (0.5 ms at 48 kHz) on the wet path; the dry path is delayed to match.

## Not implemented / honest notes

- A behavioural model, not a circuit simulation: the maker publishes no schematic or part values. Every number is our
  reading, tuned against the maker's descriptions (DESIGN.md).
- The real pedal is mono. Squealz runs two slightly different copies of the circuit (no Width control).
- The Fuzz Factory 7's Tone footswitch is not there: Tone at 100 % is out of circuit.
- Germanium hiss: Init sits at about -78 dBFS with no input (host_sim reports it as a warning). That is intended.

## Look

The PEDAL page is drawn after the maker's "Vertical" edition (portrait, knobs 2-1-2): teal metallic box, black scalloped
knobs with white line pointers, yellow-on-red comic labels, our SQUEALZ arched across the face in red with a yellow
inline, and our own sunrise: a record-pressing plant built of crates, the sun a record. Hand-drawn in code
(tools/make_skin.py). BENT: the board in mauve with a squealing piglet in the copper.

## Status

0.1.1 (2026-12-10): skin only: the status LEDs glow when on and stay dark when off, so a footswitch's state reads at a glance (`tools/led_glow.py`). Built and tested offline 2026-12-10 (validator 0 errors / 0 warnings, host_sim PASS, Q-Links unchanged), released on GitHub 2026-12-10; tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.

0.1.0 built and tested offline 2026-12-09 (python tools/build_all.py: DSP tests, native + arm32 + arm64, validator,
host_sim PASS with one intended warning, validator 0 warnings). Level match: Init pluck +0.0 dB, pad -0.9 dB; programs
-4.1 .. +3.1 dB; peaks at most 0.91 (soft limiter above -2 dBFS, ceiling 0.92). Desktop editor snapshot ok.
Installed on the MPC Key 61 2026-12-09.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT licence. Copyright (c) 2026 GreasyCratez. No third-party DSP code. Fonts used for the skin art are OFL (licences in
tools/fonts).

## Changes

* **0.2.0** (2026-12-14): the PEDAL page redone as a Blender-rendered 3D pedal on an oak table, with a control deck holding the four Q-Link columns and a card of five settings, after the Junkz, Rockz and Howlz route. Skin only: sound, parameters, `Q-Links.json` and the BENT page unchanged. Built and tested offline; not yet run on an MPC.
* **0.1.3** (2026-12-14): the Greasy.wtf mark replaces the old logo on the panel; refreshed screenshot. Sound and parameters unchanged.
* **0.1.2** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.1** (2026-12-10): The status LED now glows when the pedal is on and stays dark when it is off, so the
  footswitch's state reads at a glance on the MPC screen. Skin only: sound, parameters and Q-Links unchanged.
* **0.1.0** (2026-12-09): First release: pedal face, nine Subs voicings, Tone, Mix, BENT page, 16 programs.
