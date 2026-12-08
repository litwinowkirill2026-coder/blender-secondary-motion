# Secondary Motion Baker

[![CI](https://github.com/litwinowkirill2026-coder/blender-secondary-motion/actions/workflows/ci.yml/badge.svg)](https://github.com/litwinowkirill2026-coder/blender-secondary-motion/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/litwinowkirill2026-coder/blender-secondary-motion)](https://github.com/litwinowkirill2026-coder/blender-secondary-motion/releases/latest) ![Blender 4.4+](https://img.shields.io/badge/Blender-4.4%2B-orange)

**Physically based follow-through for antennas, chains, hoses, flags and any prop that should react when its carrier moves, with seamless loops.**

![Antennas and a flag reacting to a bumpy drive](docs/demo.gif)

Hand-keying secondary motion is slow, and real-time physics doesn't loop, drifts between runs and is hard to art-direct. This add-on treats every selected object as a **damped angular spring** driven by the real acceleration of its pivot and bakes the response into keyframes in one click.

## Features

- **Physics from your animation.** Pivot acceleration is measured from the actual animated motion (vehicle, character, camera rig) and projected into each object's local axes.
- **Seamless loops.** In *Seamless Loop* mode the oscillator is solved in the frequency domain (FFT), so the response is exactly periodic: frame `end + 1` equals frame `start`, with no warm-up pop. A Cycles F-curve modifier repeats it indefinitely.
- **One-shot mode.** For shots that start and stop, the equation is integrated from rest with sub-stepping.
- **Chains that whip.** Parent links to each other and bake them together. Links are solved root-first, so each one reacts to the already-baked motion of the link above it.
- **Wind.** A steady push plus gusts, with the gust period snapped to fit the loop a whole number of times.
- **Non-destructive.** Results go to `delta_rotation_euler` (or `delta_rotation_quaternion`), so your own rotation keys stay untouched and *Clear Bake* removes everything.
- **Art-directable.** Per-object frequency (Hz), damping ratio, strength, soft angle limit (tanh, no hard clipping), lever length, axis lock and wind response.

## How it works

Each prop is modelled as

```
θ'' + 2ζω₀·θ' + ω₀²·θ = a_local / L + wind
```

where `a_local` is the pivot acceleration in the object's own axes and `L` is the lever length. For loops, every frequency component of the forcing is multiplied by the transfer function `H(ω) = 1 / (ω₀² − ω² + 2iζω₀ω)` and transformed back. The maths lives in [`solver.py`](solver.py), which is pure NumPy and has its own unit tests.

## Install

Blender 4.4 or newer (tested on 5.3).

1. Download the ZIP from [Releases](../../releases/latest).
2. *Edit → Preferences → Get Extensions → ⌄ → Install from Disk…*

## Usage

1. Animate the carrier (vehicle, character, rig).
2. Select the props, set their spring parameters in *N-panel → Animate → Secondary Motion*. *Copy to Selected* shares one setup.
3. Choose *Seamless Loop* or *One-Shot* and press **Bake Secondary Motion**.

| Parameter | Meaning | Typical |
|---|---|---|
| Frequency | Natural sway rate | steel antenna 2–4 Hz, whip 0.8–1.5 Hz |
| Damping | 0.05 rings for long, 1.0 no overshoot | 0.1–0.25 |
| Max Angle | Soft limit of the tilt | 20–40° |
| Length | Pivot-to-mass lever (0 = object height) | — |

## Tests

```bash
pip install bpy==5.3.0
python tests/test_secondary_motion.py
```

The tests check the ODE residual of the periodic solver, that the transient solver starts at rest, that a 3-link chain bakes on objects with Euler and quaternion rotation, and that the loop closes.

## По-русски

Аддон для Blender, который делает вторичную анимацию: антенны, цепи, шланги и флажки раскачиваются от реального движения носителя. Каждая деталь считается затухающей пружиной, расчёт через FFT даёт идеально замкнутый цикл. Результат пишется в delta-вращения, исходная анимация не трогается.

## License

GPL-3.0-or-later © 2026 Kirill Litvinov
