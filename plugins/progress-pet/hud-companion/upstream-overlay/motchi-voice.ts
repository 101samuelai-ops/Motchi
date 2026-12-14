/* Motchi Voice Engine: pairs with optional local msrbuilds/voice-studio (OmniVoice / Qwen3-TTS)
 * for Voice Clone, Voice Design, and Multi-language synthesis, with instant system speech fallback. */

export type MotchiVoiceConfig = {
  enabled: boolean;
  autoSpeak: boolean;
  mode: "design" | "clone" | "system";
  language: string;
  voiceDesign: string;
  studioUrl: string;
  cloneSampleName?: string;
  agentVoices?: Record<string, string>;
};

export const DEFAULT_VOICE_CONFIG: MotchiVoiceConfig = {
  enabled: true,
  autoSpeak: false,
  mode: "design",
  language: "en",
  voiceDesign: "Warm, clear, upbeat companion voice with natural conversational pacing",
  studioUrl: "http://127.0.0.1:8000",
  cloneSampleName: "",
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

export function loadVoiceConfig(fromRouting?: Partial<MotchiVoiceConfig>): MotchiVoiceConfig {
  try {
    const local = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    return {
      ...DEFAULT_VOICE_CONFIG,
      ...(local && typeof local === "object" ? local : {}),
      ...(fromRouting && typeof fromRouting === "object" ? fromRouting : {}),
    };
  } catch {
    return { ...DEFAULT_VOICE_CONFIG, ...(fromRouting || {}) };
  }
}

export function saveVoiceConfigLocal(config: MotchiVoiceConfig) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(config));
  } catch {
    /* ignore storage quota */
  }
}

export function stopMotchiSpeech() {
  if (activeAudio) {
    activeAudio.pause();
    activeAudio = null;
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
): Promise<"studio" | "system" | "skipped"> {
  const cfg = { ...loadVoiceConfig(), ...(override || {}) };
  const text = cleanTextForSpeech(rawText);
  if (!text) return "skipped";
  stopMotchiSpeech();

  const agentPrompt = cfg.agentVoices?.[agentKey.toLowerCase()] || cfg.voiceDesign;

  // 1. Try local Voice Studio (msrbuilds/voice-studio: OmniVoice / Qwen3-TTS) when configured
  if (cfg.mode !== "system" && cfg.studioUrl.trim()) {
    const base = cfg.studioUrl.trim().replace(/\/+$/, "");
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 6000);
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
        }),
      });
      if (res.ok) {
        const blob = await res.blob();
        if (blob.size > 256) {
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          activeAudio = audio;
          audio.onended = () => {
            URL.revokeObjectURL(url);
            if (activeAudio === audio) activeAudio = null;
          };
          await audio.play();
          return "studio";
        }
      }
    } catch {
      /* fall back cleanly to system neural speech */
    } finally {
      window.clearTimeout(timer);
    }
  }

  // 2. Instant built-in system speech fallback (zero download, multi-language)
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    const utter = new SpeechSynthesisUtterance(text);
    const langEntry = VOICE_LANGUAGES.find((l) => l.code === cfg.language);
    utter.lang = langEntry?.bcp47 || "en-US";
    // Subtle pitch differentiation per agent so Motchi vs specialists feel distinct
    const pitches: Record<string, number> = { motchi: 1.08, codex: 0.96, claude: 1.0, hermes: 1.04, antigravity: 1.02 };
    utter.pitch = pitches[agentKey.toLowerCase()] ?? 1.0;
    utter.rate = 1.03;
    window.speechSynthesis.speak(utter);
    return "system";
  }

  return "skipped";
}
