# Experiments

Each experiment records:
- **hypothesis**
- **baseline**
- **method**
- **results** (with dates and hardware)
- **cost**
- **verdict**

Nothing here is a default until its verdict says GO.

## E-001 · Local speech recognition (LOC-010) · TODO

- **Hypothesis:** an Apple-Silicon-optimised recogniser gives a usable offline command path on the M2 16 GB.
- **Candidates:**
  - whisper.cpp (Metal/Core ML; MIT);
  - Apple on-device Speech (no download; needs the speech-recognition permission and an app bundle Info.plist key);
  - Windows: Windows.Media.SpeechRecognition or whisper.cpp on CPU.
- **Measure:**
  - word error rate on EN / HI / Hinglish / GU command sets;
  - RAM;
  - cold start;
  - latency from the end of speech to text;
  - idle CPU.
- **Constraint:** no download over ~500 MB without the owner's OK.

## E-002 · Echo cancellation on speakers (already shipped as experimental, off by default)

- **Baseline:** half-duplex (the mic is ignored while JARVIS speaks).
- **Result, 2026-11-03, M2 built-in speakers:**
  - two real interruptions worked;
  - real-room echo reduction was 2–14 dB (synthetic: 44–60 dB);
  - one earlier probable self-interruption.
- **Verdict:** keep it experimental; collect more data.

## E-003 · Local email summary model (MAIL-003) · TODO

Start with an extractive summary (no model). Then compare a compact on-device model for quality, hallucination and RAM.

## E-004 · NVIDIA hosted models (NVID-001) · TODO

Research from the official docs at implementation time:
- tool calling;
- limits;
- terms for commercial use.

No assumptions about free production use.

## E-005 · NotebookLM (NOTE-001) · TODO

Check the official docs:
- personal NotebookLM (no public API known; open the web app with computer control);
- the Enterprise API (licence needed).

The verdict comes before any code.
