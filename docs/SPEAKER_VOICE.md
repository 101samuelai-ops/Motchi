# Conversation speaker and natural voice — 2026-11-10

## Caller rejection correction

During the P1–P4 acceptance check, the user reported that their own words were
ignored. A stale speaker rejection in either the preview or endpoint worker could
reset the current audio buffer after more words had arrived. Rejections now check
the current audio revision before resetting it. Ambiguous fragments shorter than
1.2 voiced seconds retain their audio and request more speech. An already-matched
first question strengthens the wake reference once; later speech cannot drift it.
Transient diagnostics expose comparison score/duration/reference source, never
audio or speaker vectors. References still clear with the conversation lifecycle.

Forty-eight targeted checks and 306 conversation/capture/permission regressions
pass. The real CAM++ model accepted the public same-speaker follow-up at 0.780,
retained an uncertain 0.78-second fragment, and rejected separate English/Chinese
voices at 0.154 / -0.032. Warm comparisons took 18–257 ms in this fixture. These
checks reproduce the stale-buffer failure and protect different-speaker rejection;
they do not establish the user's real two-person acceptance. The correction is
installed and signed; all 49 runtime resources match source, nine projects
reconnected, and fresh microphone audio arrived at 27 ms. A human retest is pending.
VOICE-02 remains open.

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


## Expressive replacement after user feedback

The user accepted the name-only interruption test but found Kokoro monotone. After the allowed OS prompt, the original runtime recovered nine projects and 73 ms microphone audio age, with `local-neural` output and no issue. That confirms this was feedback about Kokoro itself.

The optional preferred output is now [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS), using the instruction-capable **1.7B CustomVoice** model, MLX 4-bit. The 0.6B CustomVoice variant ignores delivery instructions and is deliberately rejected. Fixed bilingual directions control pitch variation, emphasis and rhythm without rewriting answers or shifting Mandarin tones artificially. Warm/calm select Serena; bright selects Vivian. These are stock voices, not voice clones. Expression choices are Subtle, Natural and Expressive (default). Expressive local, basic local and system fallback are distinguished in Settings.

Setup accepts an existing MLX speech Python and separately downloaded model directory:

```sh
python3 configure_expressive_voice.py --root /private/motchi-state \
  --python /private/speech-venv/bin/python \
  --model /private/models/Qwen3-TTS-12Hz-1.7B-CustomVoice-4bit
```

Paths above are placeholders. This adapter requires Apple Silicon macOS. The verified runtime uses `mlx-audio==0.6.3` and `mlx==0.32.4`. Model source: `mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-4bit`, revision `f35faf19b0cc2160865af64ecf0f22f83d335135`. Its files were obtained from the corresponding ModelScope mirror, checked against individual SHA-256 hashes in `expressive-voice-model.json`, and retained outside Git. Upstream model license: Apache-2.0. The main weight is about 1.63 GB plus a 0.68 GB speech tokenizer. Setup downloads nothing and starts no microphone. Runtime forces offline model access, validates files in bounded memory and writes no conversation text/audio to disk.

A private process keeps inference off capture/UI threads. Background warmup loads the preferred model without speaking. A new name call cancels synthesis; cancelled audio cannot become fallback speech. Timeout, invalid samples or reaching the generation cap discard the incomplete WAV and use a disclosed fallback. Text delivery remains independent. **This is still whole-reply playback**, not streaming playback or full duplex. A longer answer or memory pressure can take longer or fall back.

Verification:

- Six deterministic contract tests cover wording/counts, fixed delivery instructions, saved expression, malformed assets/audio, budget cutoff, warming, fallback and cancellation after generation. Run with the local speech Python: `python check_expressive_voice.py` (NumPy required).
- 340 released speaker, conversation, turn, follow-up, lifecycle, Settings, desktop microphone and paired wake checks pass. The shipped Settings UI exercises expression persistence and visibly disclosed fallback.
- Actual worker generated warm/calm/bright English and Chinese samples. Warm generation was 5.48–7.47 seconds for 8.24–12.08 seconds of audio. All six local readbacks preserved the two-of-three count, outstanding-testing caveat and final question. Chinese ASR rendered 啦 as 了; readback is not a guarantee of exact pronunciation or naturalness.
- Initial direct-model cold load was 22.57 seconds, with about 3.04 GB peak MLX memory. The integrated worker's background load plus warmup later measured 11.04 seconds with filesystem caches warm. These are distinct measurements, not a guaranteed startup time.
- Human voice-quality and installed latency acceptance remain VOICE-03. Real two-person/noise acceptance remains VOICE-02. Name-only interruption is accepted by the user. No calendar or Agensi update is made.


Deployment: the exact scoped runtime was installed, signed and verified, preserving app identity, pairing, models and the enabled microphone preference. Initial startup had no project list or PCM yet; it subsequently recovered without another permission request. The final service check returned nine projects, no catalog issue, microphone `pcmReady` with 18 ms audio age, and `expressive-local` / Warm / Expressive selected. No fresh human voice-quality result is recorded. Eighteen shared-agent and eight Codex-edition export tests also pass. The original nine unstaged spoken-answer edits remain separate; released regression total is 340 (the working tree with those edits has 342).


## Adjustable speaking speed

After the embedded samples were inaudible, direct playback succeeded and the user confirmed hearing the voice but found it too slow. Native Settings → Voice & conversation now includes **Speaking speed**: 0.75× / 1× / 1.15× / 1.25× / 1.5×. Fresh settings default to 1×. The numeric preference persists independently of tone/expression; booleans, strings, NaN, infinity and out-of-range rates are rejected. Native playback enables `AVAudioPlayer` rate control before playing and updates a current reply from subsequent service snapshots, keeping exact playback-end receipts for follow-up listening. This affects all native audio engines; it does not reduce response generation time or change calendar playback.

Verification includes saved Settings and invalid input, actual selector submission as a JSON number, native rate enablement/change/default handling, and consecutive-question/speaker/cancellation checks. The endpoint fixture now suppresses its automatic endpoint queue before explicit assessment so a background thread cannot race its assertions. No production endpoint timing was changed.

Measured native rate check: a three-second silent WAV at 1.25× completed about 2.53 seconds after `play()` returned (plus 0.23 seconds for the call). Silence avoids microphone echo during the timing check. The earlier audible sample was also played at 1.25×; its total wall time includes cold output initialization and is not a pure rate measurement. The signed native update is installed and authenticated Settings saved/read back 1.25×; the live voice snapshot carries `speed: 1.25`. Tone remains Warm, expression Expressive. Native self-tests, 147 Settings/speaker/follow-up/desktop checks, the actual Settings UI, 18 shared-agent and eight Codex-edition checks pass.

Final restart boundary: Settings and native self-tests are verified in the installed app, but microphone input and project discovery are still waiting after restart. The helper reported authorization pending, the project service reported waiting on file access, and macOS UserNotificationCenter is foreground. An access-prompt check is requested; do not claim live listening recovered until it is observed. The preview is restored on loopback.

A later authenticated check recovered all nine project groups without a catalog error. Microphone preference is still enabled but no PCM has arrived; live voice remains pending the OS access check. The saved 1.25× setting remains confirmed.

After the user confirmed allowing the OS prompt, three authenticated observations verified microphone capture running with `pcmReady`, 17/70/32 ms audio age, wake detection ready, all nine projects and no capture/catalog issue. Saved speed remains 1.25× with Warm/Expressive selected. No restart or code change was needed. This closes the access-recovery check; perceived voice quality and latency acceptance remain open.
