/* Motchi Voice Engine: live OS neural voice selection + Pitch/Speed/Tone design controls
 * + Voice Clone sample recording/playback + optional local msrbuilds/voice-studio (OmniVoice / Qwen3-TTS). */

export type MotchiVoiceConfig = {
  enabled: boolean;
  autoSpeak: boolean;
  mode: "design" | "clone" | "system";
  language: string;
  voiceName?: string;
  rate?: number;
  pitch?: number;
  tonePreset?: "warm" | "crisp" | "calm" | "energetic";
  voiceDesign: string;
  studioUrl: string;
  cloneSampleName?: string;
  cloneSampleDataUrl?: string;
  agentVoices?: Record<string, string>;
};

export const DEFAULT_VOICE_CONFIG: MotchiVoiceConfig = {
  enabled: true,
  autoSpeak: false,
  mode: "design",
  language: "en",
  voiceName: "",
  rate: 1.03,
  pitch: 1.04,
  tonePreset: "warm",
  voiceDesign: "Warm, clear, upbeat companion voice with natural conversational pacing",
  studioUrl: "http://127.0.0.1:8000",
  cloneSampleName: "",
  cloneSampleDataUrl: "",
  agentVoices: {},
};

export const VOICE_LANGUAGES = [
  { code: "en", label: "English", bcp47: "en-US" },
  { code: "zh", label: "中文 (Mandarin)", bcp47: "zh-CN" },
  { code: "ja", label: "日本語 (Japanese)", bcp47: "ja-JP" },
  { code: "ko", label: "한국어 (Korean)", bcp47: "ko-KR" },
  { code: "es", label: "Español (Spanish)", bcp47: "es-ES" },
  { code: "fr", label: "Français (French)", bcp47: "fr-FR" },
  { code: "de", label: "Deutsch (German)", bcp47: "de-DE" },
] as const;

const STORAGE_KEY = "motchi-voice-config";
let activeAudio: HTMLAudioElement | null = null;
let activeAudioUrl: string | null = null;
let activeFetchAbort: AbortController | null = null;
let speechGeneration = 0;

export function loadVoiceConfig(fromRouting?: Partial<MotchiVoiceConfig>): MotchiVoiceConfig {
  try {
    const local = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    const merged: MotchiVoiceConfig = {
      ...DEFAULT_VOICE_CONFIG,
      ...(local && typeof local === "object" ? local : {}),
      ...(fromRouting && typeof fromRouting === "object" ? fromRouting : {}),
    };
    if (!merged.cloneSampleDataUrl && local && typeof local === "object" && typeof local.cloneSampleDataUrl === "string") {
      merged.cloneSampleDataUrl = local.cloneSampleDataUrl;
    }
    return merged;
  } catch {
    return { ...DEFAULT_VOICE_CONFIG, ...(fromRouting || {}) };
  }
}

export function saveVoiceConfigLocal(config: MotchiVoiceConfig) {
  try {
    // Exclude large audio blob from localStorage if > 1.5MB
    const slim = {
      ...config,
      cloneSampleDataUrl: (config.cloneSampleDataUrl?.length ?? 0) > 1_500_000 ? "" : config.cloneSampleDataUrl,
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(slim));
  } catch {
    /* ignore storage quota */
  }
}

export function listSystemVoices(langCode?: string): SpeechSynthesisVoice[] {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return [];
  const all = window.speechSynthesis.getVoices() || [];
  if (!langCode) return all;
  const prefix = langCode.toLowerCase();
  const matched = all.filter((v) => (v.lang || "").toLowerCase().startsWith(prefix));
  return matched.length ? matched : all;
}

export function stopMotchiSpeech() {
  speechGeneration++;
  if (activeFetchAbort) {
    activeFetchAbort.abort();
    activeFetchAbort = null;
  }
  if (activeAudio) {
    activeAudio.onended = null;
    activeAudio.onerror = null;
    activeAudio.pause();
    activeAudio = null;
  }
  if (activeAudioUrl) {
    URL.revokeObjectURL(activeAudioUrl);
    activeAudioUrl = null;
  }
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      /* ignore */
    }
  }
}

export async function checkVoiceStudio(studioUrl: string): Promise<boolean> {
  const base = studioUrl.trim().replace(/\/+$/, "");
  if (!base) return false;
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 2200);
  try {
    const res = await fetch(`${base}/api/health`, { signal: controller.signal }).catch(() =>
      fetch(base, { signal: controller.signal }),
    );
    return res.ok;
  } catch {
    return false;
  } finally {
    window.clearTimeout(timer);
  }
}

function cleanTextForSpeech(raw: string): string {
  return raw
    .replace(/```[\s\S]*?```/g, " code block omitted. ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[#*_>~-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 1200);
}

export async function speakMotchiText(
  rawText: string,
  agentKey = "motchi",
  override?: Partial<MotchiVoiceConfig>,
  onDone?: () => void,
): Promise<"studio" | "system" | "skipped"> {
  const cfg = { ...loadVoiceConfig(), ...(override || {}) };
  const text = cleanTextForSpeech(rawText);
  if (!text) {
    onDone?.();
    return "skipped";
  }
  stopMotchiSpeech();
  const gen = ++speechGeneration;

  const agentPrompt = cfg.agentVoices?.[agentKey.toLowerCase()] || cfg.voiceDesign;

  // 1. Try local Voice Studio (msrbuilds/voice-studio: OmniVoice / Qwen3-TTS) when configured
  if (cfg.mode !== "system" && cfg.studioUrl.trim()) {
    const base = cfg.studioUrl.trim().replace(/\/+$/, "");
    const controller = new AbortController();
    activeFetchAbort = controller;
    const timer = window.setTimeout(() => controller.abort(), 4000);
    try {
      const res = await fetch(`${base}/api/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          text,
          language: cfg.language,
          mode: cfg.mode,
          style_prompt: agentPrompt,
          voice_design: agentPrompt,
          voice_name: cfg.mode === "clone" ? (cfg.cloneSampleName || "default") : undefined,
          reference_audio: cfg.mode === "clone" && cfg.cloneSampleDataUrl ? cfg.cloneSampleDataUrl : undefined,
        }),
      });
      if (gen !== speechGeneration) {
        onDone?.();
        return "skipped";
      }
      if (res.ok) {
        const blob = await res.blob();
        if (gen !== speechGeneration) {
          onDone?.();
          return "skipped";
        }
        if (blob.size > 256) {
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          activeAudio = audio;
          activeAudioUrl = url;
          audio.onended = () => {
            if (activeAudioUrl === url) {
              URL.revokeObjectURL(url);
              activeAudioUrl = null;
            } else {
              URL.revokeObjectURL(url);
            }
            if (activeAudio === audio) activeAudio = null;
            onDone?.();
          };
          audio.onerror = () => {
            if (activeAudioUrl === url) {
              URL.revokeObjectURL(url);
              activeAudioUrl = null;
            } else {
              URL.revokeObjectURL(url);
            }
            if (activeAudio === audio) activeAudio = null;
            onDone?.();
          };
          await audio.play();
          return "studio";
        }
      }
    } catch {
      if (gen !== speechGeneration) {
        onDone?.();
        return "skipped";
      }
      /* fall back cleanly to system neural speech */
    } finally {
      window.clearTimeout(timer);
      if (activeFetchAbort === controller) activeFetchAbort = null;
    }
  }

  if (gen !== speechGeneration) {
    onDone?.();
    return "skipped";
  }

  // 2. Live OS neural speech with exact selected voice, pitch, and speed
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    const utter = new SpeechSynthesisUtterance(text);
    const langEntry = VOICE_LANGUAGES.find((l) => l.code === cfg.language);
    utter.lang = langEntry?.bcp47 || "en-US";
    const voices = listSystemVoices(cfg.language);
    const chosen = cfg.voiceName ? voices.find((v) => v.name === cfg.voiceName) : voices[0];
    if (chosen) utter.voice = chosen;
    const basePitch = typeof cfg.pitch === "number" ? cfg.pitch : 1.04;
    const offsets: Record<string, number> = { motchi: 0.04, codex: -0.06, claude: 0, hermes: 0.02, antigravity: 0.01 };
    utter.pitch = Math.max(0.5, Math.min(1.8, basePitch + (offsets[agentKey.toLowerCase()] ?? 0)));
    utter.rate = Math.max(0.6, Math.min(1.6, typeof cfg.rate === "number" ? cfg.rate : 1.03));
    utter.onend = () => onDone?.();
    utter.onerror = () => onDone?.();
    window.speechSynthesis.speak(utter);
    return "system";
  }

  onDone?.();
  return "skipped";
}
