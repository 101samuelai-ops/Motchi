# Local conversation and agent coordination

Research and implementation review: 2026-11-13. The user requires no paid cloud
voice API. Speech stays local; Motchi's answer model continues using the existing
configured Codex provider. Local speech does not mean that the text answer model
is running locally.

## Model choice

2026-11-19 correction: standard macOS speech is now the default output engine,
using Tingting for Chinese and Samantha for English. Local recognition and turn
detection are unchanged. The neural and expressive engines remain selectable in
Voice settings. This supersedes the earlier default below: on the current loaded
machine the expressive probe stopped after partial output at 72.93 seconds, and a
later attempt also failed. Standard output generates a complete utterance before
playback. A short Chinese probe produced 6.25 seconds of audio in 13.71 seconds;
this is not a low-latency or human naturalness acceptance result.

The separate spoken processing filler (including “让我看看”) is disabled. Thinking
feedback stays visible. Dismissal immediately stops local playback and cancels the
voice turn; delayed audio from that turn is ignored even after reopening. A fresh
wake may open the bubble before taking another spoken turn. The microphone toggle
still controls wake capture independently; dismissal does not change that setting.

The current machine is an Apple M2 with 8 GB of memory. Keep the already working
Qwen3-ASR, Smart Turn and Qwen3-TTS/MLX pipeline, with the existing 1.7B CustomVoice
model. This is a practical bilingual choice for this machine, not a universal best
voice model. No speech API key, paid speech service or new text model is enabled.

| Project | Fit for Motchi | Decision |
| --- | --- | --- |
| [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) with [MLX Audio](https://github.com/Blaizzy/mlx-audio) | Bilingual preset voices and an existing Apple Silicon runtime | Use the installed local model; shorten style instructions and stream PCM |
| [Smart Turn](https://github.com/pipecat-ai/smart-turn) | Local acoustic end-of-turn prediction, including Chinese and English | Combine with silence, sentence cues and current question context |
| [Moshi](https://github.com/kyutai-labs/moshi) | Full-duplex research system; 7B model competes with desktop tools on an 8 GB Mac | Do not replace the running bilingual stack without hardware measurements |
| [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) | Lightweight local speech; Chinese absent from the reviewed language list | Not the default for this bilingual request |
| [Chatterbox](https://github.com/resemble-ai/chatterbox) | Reviewed README marks the repository retired; English Turbo/Nano and separate multilingual options | No migration based on English-only speed claims |

The smaller Qwen3-TTS 0.6B CustomVoice model remains an experiment. Metadata was
retrieved, but the official weight request timed out and the mirror returned HTTP
403. No successful download, model change or smaller-model benchmark is claimed.

## Turn-taking

The [VAD guidance](https://developers.openai.com/api/docs/guides/realtime-vad) and
[voice-agent guidance](https://developers.openai.com/api/docs/guides/voice-agents)
were read for conversation design, not as a decision to adopt a cloud voice API.
Silence alone does not prove that the person has finished. Motchi combines local
audio evidence with transcript/context and keeps Talk/Finish controls available.

- Natural mode can accept a confident complete utterance after 560 ms; uncertain
  boundaries wait longer. Patient mode waits at least two seconds.
- Fillers and unfinished clauses hold the turn. A short contextual answer or
  explicit follow-up can complete after 1.2 seconds of stable silence.
- Ordinary answers use bounded PCM chunks over one native audio clock. Playback
  starts early only with sufficient buffer and measured production headroom;
  otherwise it waits for the full utterance. Partial failure never repeats the
  answer in a different fallback voice.
- Existing wake/capture ownership, output suppression, cancellation and Pause
  remain. This does not provide full duplex, reliable speaker identity or proven
  far-field wake accuracy.

## Measured limits

Synthetic English/Chinese phrases were generated locally, without capturing or
playing user speech. After shortening style instructions, warm first chunks arrived
in 0.930–1.006 seconds; complete generation took 3.556–4.488 seconds. The cold
English trial still took 22.234 seconds overall, with its first chunk at 18.602
seconds. These small samples are synthesis measurements, not end-to-end response
times or a human naturalness score. The final adaptive native buffering policy may
wait for complete generation at the saved 1.25× speaking speed. Earlier scratch
benchmark estimates of playback readiness use an older threshold and must not be
reported as actual current playback onset.

Human wake, pause, interruption, voice quality and long-conversation acceptance
remain open. Recent discussion replay is bounded to 24 messages/16,000 characters;
the popup shows up to 120 messages in memory. Neither is unlimited durable memory.

## One conversation owner

Agent HUD supplies session discovery, its original message queue, receipt tracking,
paper-plane events and final-answer feed. Motchi presents supported questions with
agent/project attribution, returns answers to their original owner and displays
completed replies. Permission ownership stays separate. Explicit task routing uses
the selected/uniquely assigned reachable chat; ambiguous choices retain the exact
original task. Automatic fresh-chat creation remains unimplemented. Unknown limits
remain unavailable; token counts never substitute for a model's remaining allowance.

The native host, main companion and plugin cache must ship together. See project
memory for rollout state; source changes alone do not update a running app.


## Particle conversation surface (2026-11-19)

The conversation header now contains a sound-reactive particle sphere. User captions
align right and Motchi replies align left. More (···) contains projects, saved drafts,
receipts, enquiries/paper planes and settings; fresh drafts open their review there.
General chat uses catalog metadata without waiting for a full project scan. Explicit
project/file queries and task/question owners retain their full-context routes.
The remaining full-project snapshot timeout is tracked separately from general chat.
