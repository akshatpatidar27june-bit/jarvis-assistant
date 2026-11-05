# Wake-word models (debug builds only)

From openWakeWord v0.5.1 release assets (github.com/dscripka/openWakeWord):

| File | Licence |
|------|---------|
| `melspectrogram.onnx` | openWakeWord feature model (Apache-2.0 project; see its README) |
| `embedding_model.onnx` | Google speech_embedding, converted by openWakeWord (Apache-2.0) |
| `hey_jarvis_v0.1.onnx` | **CC BY-NC-SA 4.0 — non-commercial.** |

These sit in `src/debug/` so release builds never contain them. Before any public
release, train our own wake-word model on commercially usable data and put it in
`src/main/assets/wake/` (docs/ANDROID.md, "Wake word").

**Not in the public repository:** `hey_jarvis_v0.1.onnx` is licensed for non-commercial
use only, so it isn't shipped here. For your own testing, download it from the
openWakeWord v0.5.1 release and put it in this folder; without it the app simply has
no wake word (everything else works).
