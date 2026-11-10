# Conversation speaker and natural voice — 2026-11-10

The user chooses the person who calls Motchi for each conversation, with **Warm & friendly** as the default output tone. This update targets the native Mac companion. It does not update the calendar APK or change recognition providers.

## Behavior

- While a voice question is processing, ordinary microphone frames go only to the local wake/noise path. They are not transcribed as continuations, appended to history or allowed to withhold an answer. A fresh Motchi/莫奇 wake cancels the old answer generation, starts a new addressed question and keeps the existing popup visible. Repeated names during active listening still do not replay its entrance.
- Local CAM++ speaker embeddings compare the wake caller with subsequent speech. Each complete candidate and longer overlapping windows are checked before partial captions, ASR or answer submission. A different voice is ignored; uncertainty is visible in the same conversation. The reference stays in RAM across follow-ups and project changes and clears on goodbye, Pause, manual Talk or a new wake interruption. No permanent enrollment, identity claim or permission authentication is added.
- Short wake calls may not provide enough voice information. Motchi then shows a learning state and uses the first clear addressed sentence after that wake (or Talk) as the reference. This assumes the caller speaks that first question alone; it cannot determine who owns a very short wake if another person immediately takes over. Simultaneous overlapping speech is not separated. Similar voices, short utterances and room acoustics can still cause mistakes. Optional-model absence is labelled unavailable, with the existing basic voice path retained; a configured model failure rejects the candidate instead of silently accepting it.
- Settings → Voice & conversation adds **Follow the caller’s voice** and **Voice tone**: Warm & friendly, Calm, Bright. Disabling/enabling speaker focus ends the current conversation and clears its reference. Local Kokoro voices change speaker and pace for English/Chinese. Unknown English identifiers are spelled instead of silently omitted; contractions, Motchi pronunciation, task counts and percentages are normalized for synthesis. The written answer is unaffected.
- Optional natural speech runs independently of answer delivery. Text arrives first. A failed model uses the existing system voice with a visible status. Cancelled synthesis cannot fall back or publish stale audio. Playback echo suppression remains: this is not full duplex and cannot isolate a person talking over Motchi’s own output.

## Local installation and provenance

Models and private configuration are outside Git. `configure_voice_models.py` accepts an existing speech Python interpreter, a separately downloaded speaker model and a pinned voice archive. It validates checksums, rejects unsafe archive paths and preserves the venv interpreter path. No microphone is started by setup. Runtime workers use bounded private pipes, validate model hashes at load and retain no last-request audio/text while idle.

- Runtime: [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), installed 2.0.1, Apache-2.0.
- Speaker: [3D-Speaker CAM++](https://github.com/modelscope/3D-Speaker), bilingual `3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx` from the official sherpa [speaker model release](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models). Toolkit license: Apache-2.0. Downloaded model SHA-256: `aa3cfc16963a10586a9393f5035d6d6b57e98d358b347f80c2a30bf4f00ceba2`.
- Speech: [Kokoro 82M v1.1 Chinese/English](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh), `kokoro-int8-multi-lang-v1_1.tar.bz2` from the official sherpa [TTS model release](https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models). The archive includes Apache-2.0 LICENSE. GitHub release SHA-256: `259c9c8bc906d6078e4e0570421885dabb68b539c2f970fcbb890a58eeaf3e9c`.
- Voice presets: English af_maple / bf_vale / af_sol and Chinese zf_001 / zf_002 / zf_003, at 1.00 / 0.94 / 1.06 pace. These are stock voices, not clones. Labels describe presets, not automatic emotional understanding.

Model licensing/provenance does not establish Agensi eligibility or complete commercial redistribution review. The archive also contains optional espeak data; the installed sherpa 2 runtime uses its lexicons, not espeak. Nothing is uploaded to Agensi or bundled into the paid text skill by this change.

## Verification

37 targeted checks cover caller/different-voice handling, a speaker change within an utterance, insufficient wake information, model failure, late reset races, reference lifecycle, settings, tones and cancelled/fallback audio. Existing microphone, follow-up, conversation, routing, project, endpoint, paired-service and privacy regressions pass. The shipped Settings UI test checks the actual selector, persistence and visible rejection message.

The real CAM++ model accepted a public JFK recording’s first complete segment and a later same-speaker segment (cosine 0.849 / 0.721), and rejected the separate English and Chinese speech fixtures (0.143 / -0.049). Warm comparisons took approximately 168–198 ms. A short 0.78-second trailing fragment was rejected as uncertain identity; this illustrates the limitation rather than a perfect-speaker claim. These fixtures do not establish human two-person or overlapping-speech accuracy.

All six tone/language combinations generated playable WAVs. Warm English and Chinese samples were transcribed back locally: both retained the full intended content after contraction/pronunciation correction (ASR spells the English product name “Machi”). Synthesis of these 4–7-second samples takes approximately 4–6 seconds on this Mac. This is a naturalness option, not a claim of faster audio or GPT-live parity. Written answers do not wait for it. Human voice quality and multi-person conversation acceptance remain open.


The exact scoped runtime is installed and its app signature verifies. The running service restored nine project groups, `speakerFocus=true`, `voiceTone=warm`, and spoken replies enabled. Wake detection is ready, microphone capture is running with 70 ms audio age and no reported issue. Models were warmed without test recording. The native popup was reopened. This is live service/capture verification; the requested human interruption and tone trial is still pending.


The numeric speech check preserved “two of three” and “sixty-seven percent” exactly in English ASR readback. Chinese readback retained the two task counts but returned a homophone for the final digit of 67%; its perceived pronunciation needs the human voice-quality check. Nine deterministic number-conversion cases cover both languages. Short wake enrollment now waits for enough of the first addressed sentence without clearing its earlier words.


Final-restart limitation: after installing the numeric/short-wake refinements, the service and both local model workers are running, but project discovery remains at zero and the microphone has not delivered its first frame. A process sample shows the project service waiting in a filesystem open. The earlier nine-project/70 ms check belongs to the preceding restart; it is not final human acceptance. A macOS Documents/microphone prompt check is requested. Published runtime resources match the installed bytes; original pending edits remain unstaged.
