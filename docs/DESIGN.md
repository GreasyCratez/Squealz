# Squealz: design notes

Squealz is a GreasyCratez insert effect for standalone MPCs, modelled on the **Fuzz Factory** pedal (the classic
five-knob circuit: Vol, Gate, Comp, Drive, Stab). Started 2026-12-08 (brief `briefs/Squealz-brief.md`), built
2026-12-09. uid `Sqlz`, slug `squealz`, BENT **REV GC-49** (mauve mask, squealing piglet).

## Sources (numbers and behaviour only; no text, artwork or code copied)

- The maker's instruction sheets, read 2026-12-08 (`FuzzFactory2020Instructions.pdf`, the Fuzz Factory 7 sheet): the
  knob names are approximate, they set operating levels and biases of two NOS germanium transistors; what each control
  does; the example settings in o'clock (our programs 1 to 5). The sheets give **no schematic, voltages, frequencies or
  part values**.
- Product photos from the maker's site (`briefs/Squealz-ref/`, reference only, never shipped): the "Vertical" edition
  (`photo_front.jpg`, the face we draw), the hand-painted and Vexter editions (knob and lettering detail).
- General knowledge of two-transistor germanium fuzz circuits of the Fuzz Face family (bias set by resistor networks,
  leakage, coupling caps, a supply that can be starved). Topology only.

Everything numeric below is **our reading**, tuned by measurement against the sheet's descriptions.

## The model (src/squealz_engine.h)

Behavioural, not a netlist: a two-transistor nodal model with a per-sample Newton solve was considered (brief, route 1)
and rejected for CPU on the MPC's 32-bit ARM cores; the behavioural route keeps the interactions the pedal is about.

```
in -> Input trim -> input coupling HP (Subs: 22 Hz .. 460 Hz)
   -> 2x oversampling (47-tap Kaiser half-band FIR, polyphase; 23 samples latency, the dry path is delayed to match)
   -> + feedback (kfb x band-pass of the output) + thermal noise (1.5e-5)
   -> Q1: germanium curve (square-law knee of width 0.12 round cut-off, leakage 0.03 below), gain 7 x (1 - Comp/2),
          bias = supply(Stab) - Gate dead zone - Comp's dynamic bias shift (an envelope of Q1's own output: depth
          0.1..0.9, release 15..215 ms with Comp)
   -> Miller LP 9 kHz -> interstage HP (Subs: 20..105 Hz) -> Comp "pinch" (subtracts a 900 Hz LP: thin, nasal)
   -> Q2: germanium curve, gain 1.2 + 40 Drive^2 (pinched: a fixed 1.5, Drive dead), bias follows Comp, saturation =
          supply, which sags with Q2's output when Stab is below 2:00 (soft, squishy)
   -> Miller LP 7 kHz -> output coupling HP 12 Hz -> feedback tap (TPT band-pass, Q 3)
   -> decimate -> Tone (one-pole LP 350 Hz .. 19.5 kHz; 100 = out of circuit) -> Vol -> soft limiter above -2 dBFS, ceiling 0.92
   -> Mix with the delayed dry -> On (true bypass, 5 ms crossfade)
```

- **Squeal**: the loop gain (small signal, gate open) is
  `L = 0.25 + 2.8 (1 - Stab) + 0.35 (1 - Gate) + 0.2 Drive - 1.0 pinch`, and the feedback coefficient is `L` divided by
  the forward small-signal gain at the open-gate bias. Past L = 1 the circuit oscillates by itself (thermal noise starts
  it), with or without input, at the band-pass pitch. The Gate's dead zone and starving still choke it: the gate is part
  of the loop, as on the real pedal.
- **Squeal pitch** (octaves above 45 Hz): `5.8 Stab/0.92 + 0.9 (Gate - 0.5) - 0.6 (Drive - 0.5) + 0.35 (Comp - 0.5)
  + 0.12 (Subs - 5)`, 30 Hz .. 6 kHz. The sheet says Stab, Gate, Drive and Comp all "set the feedback pitch": they do.
- **Supply**: `0.32 + 0.68 Stab^0.6`; it scales both stages' bias and saturation. A make-up gain of `(1 + 6 pinch) / supply`
  keeps Vol near its place when the circuit is starved or pinched.
- **Gate**: Q1's bias is pulled down by `0.75 Gate + 0.35 Gate^4`: at noon it sits on the knee (a little gating, a
  germanium 2nd harmonic), past 2:00 small signals, hiss and squeal fall into cut-off.
- **Stereo**: two copies of the circuit; the right one has 3.5 % more Q1 gain, a 2.5 % higher squeal pitch and a bias
  0.01 higher, so squeals beat slightly. Fixed (no Width control).

## Measured (tests/dsp_test.cpp, 2026-12-09, 44.1 kHz)

Stab sweep, no input, Gate 7:00, Comp 10:00, Drive 12:00:

| Stab (o'clock) | loop gain | squeal (set) | squeal (measured) | level |
|---|---|---|---|---|
| 5:00 | 0.70 | - | silent | -92 dBFS |
| 4:00 | 0.98 | - | silent | -89 dBFS |
| 3:00 | 1.26 | 1035 Hz | 1000 Hz | -21 dBFS |
| 2:00 | 1.54 | 669 Hz | 658 Hz | -20 dBFS |
| 1:00 | 1.82 | 432 Hz | 433 Hz | -20 dBFS |
| 12:00 | 2.10 | 279 Hz | 285 Hz | -20 dBFS |
| 11:00 | 2.38 | 180 Hz | 188 Hz | -21 dBFS |
| 10:00 | 2.66 | 116 Hz | 125 Hz | -22 dBFS |
| 9:00 | 2.94 | 75 Hz | 84 Hz | -22 dBFS |

- The same squealing setting (Stab 0.65) with Gate fully clockwise: -115 dBFS (the gate chokes it).
- Pitch at Stab 0.65: Gate 7:00 564 Hz, Gate 10:00 680 Hz; Drive 7:00 694 Hz, Drive 5:00 458 Hz.
- Drive 7:00 -> 5:00: +13.4 dB of level change at Comp 11:00, **0.0 dB at Comp 5:00** (the sheet: Drive does nothing there).
- A -40 dBFS tone: -28.6 dBFS out with the gate open, -53.2 dBFS with it closed.
- 2nd harmonic against the fundamental, 220 Hz in at -24 / -18 / -12 dBFS: Octave Ghost -6.2 / -8.1 / -10.2 dB, Smooth
  -31 / -19 / -24 dB, Init -12 / -9 / -9 dB.
- Velcro sputters: 260 near-silent 2 ms windows in the note decays of an 8-note pluck, Smooth 0.
- Level against bypass (BS.1770, the house `level_check`): Init 0.0 dB pluck / -0.9 dB pad; programs -3.9 .. +3.5 dB.
- CPU on the PC (one instance, stereo, 48 kHz, bends on): 1.2 % of one core. The MPC's figure is not measured.

## Decisions

- **Face: the maker's "Vertical" edition** (portrait, knobs 2-1-2), not the landscape classic with five knobs in a row.
  It is a real Fuzz Factory face; it sits upright like every GreasyCratez pedal; and it lets the Q-Links run in vertical
  columns (house rule 2026-12-05), which five knobs in one row cannot. Q-Link columns: Vol + Drive / Comp + On (the LED)
  / Gate + Stab / Input + Subs + Tone + Mix. Program Mode Q-Links put Gate, Comp, Drive, Stab together.
- **Fuzz Factory 7 extras as ours**: Subs (9-way voicing) and Tone (no Tone On footswitch: Tone at 100 is out of circuit).
  The brief's Clean Up (a simulated guitar volume knob) and Width were dropped to keep the outboard column at four;
  Input covers the level side of Clean Up.
- Pots are 0..100 shown in **o'clock** (7:00 = 0, 12:00 = 50, 5:00 = 100) so the sheet's settings dial in.
- Programs 1-5 are the sheet's example settings with Vol trimmed per program to sit near bypass (the sheet uses
  Vol 10:00 for all; our Vol taper is our own).
- Squealing programs (Radio, Whistle Drone, Bent: Hot Germanium, Bent: Cross-Talk Choir, Bent: Silicon Scream) sound
  with no input, on purpose. host_sim warns about Init's -72 dBFS hiss floor: that is the germanium noise, expected.

## BENT (REV GC-49)

Eight parameters after Mix: Battery, Hot Ge, Big Cap, X-Talk, Finger, Scratch, Pair (Ge / Si / Ge+Si), Bend. Bend off
is bit-identical to the stock circuit for every program with every bend knob moved (test). Each bend at 100 % changes
the sound and stays under full scale; all of them at 100 % with every Pair, Stab 9:00 and Vol 5:00 stay finite.

| Bend | Circuit act | What it does |
|---|---|---|
| Battery | a trimmer in the battery lead | supply x (1 - 0.5 a), extra sag, Q1 bias drops with a slow (0.4 s) battery envelope: gasps and chokes |
| Hot Ge | a heat gun taped to Q1 | leakage +0.3 a, bias and squeal pitch wander (new target every 0.3 s), loop gain +0.4 a |
| Big Cap | a 470 uF across the feedback cap | squeal pitch down by up to 3.2 octaves |
| X-Talk | a croc lead between the channels' feedback nodes | each channel's feedback also gets the other's (35 % at full) |
| Finger | body contacts on Q1's base | 50 Hz hum (and its 3rd) into the base, squeal pitch down 0.8 octave |
| Scratch | a gritty pot in the volume wiper | random wiper lifts (drop to 0 or jump to 15..115 %) for up to 40 ms |
| Pair | jumpers | Si: no leakage, a harder knee, a hotter small-signal gain; Ge+Si: Q1 germanium, Q2 silicon |

Sources for the bends: general circuit-bending practice (starved supplies, body contacts, cap swaps, cross-patching);
no specific design copied.

## Face

Pedal face drawn after the reference photo (`briefs/Squealz-ref/photo_front.jpg`, never shipped), by `tools/make_skin.py`
(skin only; built and tested offline; not installed, not seen on the MPC screen).

| Part | Real pedal | Ours |
|---|---|---|
| Enclosure | portrait die-cast box, 0.533 : 1, satin metallic teal, lighter at the top, rounded corners, light edge | same proportions (325 x 610 px), teal sampled from the photo, flake, soft clouding, bevelled edge; chrome jack nuts at 53 % height |
| Knobs | five glossy black, about 12 soft scallops, white line pointer, 2-1-2 layout | same layout and positions (fractions of the box), scalloped dome with gloss highlight and contact shadow baked in; pointer only in the film strip (127 frames, 68 px) |
| Labels | yellow comic lettering, red outline | Bangers (OFL) with a red stroke; VOL GATE COMP DRIVE STAB; a small dark value window under each |
| Maker's mark | red block "ZVEX" between the top knobs | our Greasy.wtf logo in red, outlined like the comic letters |
| LED | small red dome above the name | red dome in a bezel, a touch button bound to On (lit / dark) |
| Name | arched, tall condensed letters, red with a yellow inline | SQUEALZ, same construction (Barlow Semi Condensed, squeezed, tilted along the arch) |
| Artwork | orange rays, yellow sun, puffy clouds, grey power station, signature | rays from a record sun (black grooved rim, yellow label), clouds in the same colour balance, a plant of stacked milk crates with crate-stack chimneys puffing pink clouds, a small Greasy.wtf logo as the signature |
| Footswitch | round warm chrome over a hex nut, dark button | same, drawn lit |
| Outboard (ours) | none | OURS panel in the same teal: column D (Input, Subs, Tone, Mix) and a printed settings card |

Q-Link columns: A Vol, Drive; B Comp, On (LED); C Gate, Stab; D Input, Subs, Tone, Mix. Bank Direction Column.

Still differs: the real art is painted with fine gradients and a tall Art Deco building; ours is flat poster colour and
crates. The real clouds are more orange and feathered. The real knobs show a chrome collar ring. The real wordmark and
lettering have hand-drawn irregularity.
