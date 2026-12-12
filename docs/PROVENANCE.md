# Provenance

This repository (`shilex`, presented to users as **JARVIS**) is a clean,
independent implementation started on 2026-10-06.

## Relationship to the earlier prototype

An earlier personal prototype existed, derived from a different open-source
project. This repository does **not** derive from it:

- No source code, UI code, prompts, assets, artwork, sounds, file layout,
  identifiers, comments or architecture were copied or consulted.
- The earlier prototype's source tree was not opened at any point during
  this implementation. The only exposure was the titles of its four most
  recent commits, visible in tooling metadata at session start.
- The input to this implementation was a written **functional product brief**
  (desired behaviour and features), which describes *what* the product
  should do, not *how* the prototype did it.

## Ongoing rules

1. Do not open, paste from, or diff against the prototype's repository.
2. All artwork, shaders, icons and sounds are created for this repository.
3. Third-party code arrives only as declared dependencies, recorded in
   `THIRD_PARTY_NOTICES.md` with their licences.
4. Any snippet adapted from public documentation (e.g. SDK examples) is noted
   in a code comment with its source and licence.

## Log

| Date | Event |
|------|-------|
| 2026-10-06 | Repository created; architecture approved; Milestone 1 started. |
| 2026-10-06 | Milestone 1 foundation implemented (core, AI runtime, audio, safety, desktop UI, docs). |
| 2026-10-12 | Routines and weather added. Weather data: Open-Meteo free API (non-commercial terms; needs a paid plan or another provider before a commercial release). |
| 2026-10-24 | Read my files: PDF text via pypdf (BSD-3-Clause); Word/PowerPoint parsed from their own XML (no extra library). |
| 2026-11-01 | Android wake word (test only): openWakeWord v0.5.1 ONNX models in debug builds only — `hey_jarvis_v0.1.onnx` is CC BY-NC-SA 4.0 (non-commercial; must be replaced by our own model before release), feature models Apache-2.0; ONNX Runtime Android (MIT). Detection code written new from openWakeWord's documented pipeline. |
| 2026-11-03 | Hand gestures (optional extra): MediaPipe Tasks + hand_landmarker.task model (Apache-2.0), OpenCV (Apache-2.0). Recogniser and the redesigned orb written new; a third-party Three.js orb demo was only looked at for ideas (it has no licence, so none of its code was used). |
| 2026-11-01 | Android app (A1 voice, A2 phone basics): Kotlin, AndroidX and OkHttp (Apache-2.0); weather from the same Open-Meteo free API as desktop (same non-commercial caveat). Written new, nothing copied from other assistants. |
| 2026-11-03 | Android local commands: Vosk Android 0.3.75 (Apache-2.0, with JNA, Apache-2.0/LGPL dual) and the `vosk-model-small-en-in-0.4` model (Apache-2.0 per alphacephei.com/vosk/models, checked 2026-11-03), downloaded at build time with a pinned SHA-256, not stored in git. Router, actions and sound-alike table written new. |
| 2026-11-03 | Android echo canceller: SpeexDSP 1.2.1 (`mdf.c`, `preprocess.c`, KISS FFT and headers; BSD-3-Clause, Xiph.org and others; licence kept in `android/app/src/main/cpp/speexdsp/COPYING`), downloaded from the official xiph/speexdsp GitHub release (tarball SHA-256 d17ca363…b91a7) and compiled unchanged; `config.h`, `speexdsp_config_types.h` and the JNI bridge written new. |
| 2026-11-05 | Android click-by-sight (`AimGrid`, `SightAim`, `ui_tap_seen`): the idea of aiming on a labelled grid instead of pixel coordinates came from reading the README of kuafuai/andee (Apache-2.0 with extra conditions that forbid shipping its code inside another product). Earlier the same day some of its source was read for a security review (command dispatcher, turn guards, vault, version check); its aiming files (`Locator.kt`, `AimHints.kt`, `AimParts.kt`) were never opened. The code, grid layout and prompts here were written new for this repository. |
| 2026-11-05 | Android `task/TurnTrust` (risky tools need the user's tap after screen text was read, until the user speaks again): the idea of a code-level rule keyed on whose words a turn is acting on came from the kuafuai/andee security review noted above. Its rule is per turn origin (notifications, other devices); ours marks the turn as soon as screen text arrives and fits JARVIS's own capability risk levels and Allow card. Written new; no code copied. |
| 2026-12-12 | Desktop control-centre redesign: original procedural humanoid portrait, facial geometry, shading, torso, reticles and native QML surfaces written for this repository. No photographs, downloaded meshes, older prototype assets, new dependencies or copied third-party UI code. |
