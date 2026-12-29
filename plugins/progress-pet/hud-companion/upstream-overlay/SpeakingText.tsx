/**
 * SpeakingText: Natural speech-cadence streaming reveal + clean Markdown renderer.
 * - Renders **bold**, *italic*, `inline code`, fenced code blocks with Copy,
 *   headings, bullets, rounded-square numbered badges (1, 2, 3), @agent and /action pills.
 * - Reveals word/CJK clusters with subtle punctuation pauses and adaptive catch-up speed.
 * - Click to finish immediately; never replays loaded history (`animate={false}`).
 */
import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { SimpleBotIcon } from "./SimpleBotIcon";
import "./parallel-run.css";

export type MarkdownBlock =
  | { kind: "code"; lang: string; code: string }
  | { kind: "heading"; text: string }
  | { kind: "ordered"; items: { num: string; text: string }[] }
  | { kind: "unordered"; items: string[] }
  | { kind: "paragraph"; text: string };

export function parseMarkdownBlocks(raw: string): MarkdownBlock[] {
  const blocks: MarkdownBlock[] = [];
  const lines = String(raw ?? "").replace(/\r\n/g, "\n").split("\n");
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i++;
      continue;
    }
    if (line.trimStart().startsWith("```")) {
      const lang = line.trimStart().slice(3).trim();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trimStart().startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      blocks.push({ kind: "code", lang, code: codeLines.join("\n") });
      continue;
    }
    const hMatch = line.match(/^#{1,4}\s+(.+)$/);
    if (hMatch) {
      blocks.push({ kind: "heading", text: hMatch[1].trim() });
      i++;
      continue;
    }
    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items: { num: string; text: string }[] = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        const m = lines[i].match(/^\s*(\d+)[.)]\s+(.*)$/);
        if (m) items.push({ num: m[1], text: m[2].trim() });
        i++;
      }
      blocks.push({ kind: "ordered", items });
      continue;
    }
    if (/^\s*[-*•]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*•]\s+/, "").trim());
        i++;
      }
      blocks.push({ kind: "unordered", items });
      continue;
    }
    const para: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trimStart().startsWith("```") &&
      !/^#{1,4}\s+/.test(lines[i]) &&
      !/^\s*\d+[.)]\s+/.test(lines[i]) &&
      !/^\s*[-*•]\s+/.test(lines[i])
    ) {
      para.push(lines[i]);
      i++;
    }
    if (para.length) blocks.push({ kind: "paragraph", text: para.join("\n") });
  }
  return blocks;
}

const INLINE_RE = /(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`|@[a-zA-Z0-9_-]+|\/[a-zA-Z0-9_-]+)/g;

export function renderInlineMarkdown(text: string): ReactNode[] {
  const parts = String(text ?? "").split(INLINE_RE);
  return parts.map((part, idx) => {
    if (!part) return null;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return <em key={idx}>{part.slice(1, -1)}</em>;
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code key={idx} className="speak-inline-code">
          {part.slice(1, -1)}
        </code>
      );
    }
    if (/^@[a-zA-Z0-9_-]+$/.test(part)) {
      const key = part.slice(1).toLowerCase();
      return (
        <span key={idx} className="mh3-agent-inline">
          <SimpleBotIcon agent={key} size={12} />
          <span>{part}</span>
        </span>
      );
    }
    if (/^\/[a-zA-Z0-9_-]+$/.test(part)) {
      return (
        <span key={idx} className="mh3-action-inline">
          {part}
        </span>
      );
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

function nextSpeechStep(fullText: string, cursor: number): { next: number; pauseMs: number } {
  if (cursor >= fullText.length) return { next: fullText.length, pauseMs: 0 };
  const remaining = fullText.length - cursor;
  // Adaptive catch-up so long replies never feel sluggish.
  const catchup = remaining > 160 ? 5 : remaining > 80 ? 3 : 1;
  let next = cursor;
  for (let c = 0; c < catchup && next < fullText.length; c++) {
    const slice = fullText.slice(next);
    const match = slice.match(/^(\s+|[\u4e00-\u9fff]{1,2}|[a-zA-Z0-9'_$%-]+|[^\s])/);
    next += match ? match[0].length : 1;
  }
  const tail = fullText.slice(cursor, next);
  let pauseMs = 28;
  if (/[.?!。？！]\s*$/.test(tail)) pauseMs = 135;
  else if (/[,;:，；：]\s*$/.test(tail)) pauseMs = 75;
  else if (/\n\s*$/.test(tail)) pauseMs = 95;
  if (remaining > 160) pauseMs = Math.max(14, Math.round(pauseMs * 0.45));
  else if (remaining > 80) pauseMs = Math.max(18, Math.round(pauseMs * 0.65));
  return { next, pauseMs };
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

export function useSpeakingReveal(
  fullText: string,
  options: { animate: boolean; isStreaming: boolean },
) {
  const { animate, isStreaming } = options;
  const shouldAnimate = animate && !prefersReducedMotion();
  const [cursor, setCursor] = useState(() => (shouldAnimate ? 0 : fullText.length));
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    if (!shouldAnimate) {
      setCursor(fullText.length);
      return;
    }
    if (cursor > fullText.length) {
      setCursor(fullText.length);
      return;
    }
    if (cursor >= fullText.length) return;
    const { next, pauseMs } = nextSpeechStep(fullText, cursor);
    timerRef.current = window.setTimeout(() => {
      setCursor(next);
    }, pauseMs);
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, [fullText, cursor, shouldAnimate]);

  const skipToEnd = useCallback(() => {
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    setCursor(fullText.length);
  }, [fullText.length]);

  const visibleText = shouldAnimate ? fullText.slice(0, cursor) : fullText;
  const isRevealing = shouldAnimate && (cursor < fullText.length || isStreaming);

  return { visibleText, isRevealing, skipToEnd };
}

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<number | null>(null);
  useEffect(() => () => {
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
  }, []);

  const onCopy = (e: React.MouseEvent) => {
    e.stopPropagation();
    void navigator.clipboard?.writeText(code).then(() => {
      setCopied(true);
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      timerRef.current = window.setTimeout(() => setCopied(false), 1400);
    }).catch(() => {});
  };

  return (
    <div className="speak-code-block">
      <div className="speak-code-head">
        <span>{lang || "code"}</span>
        <button type="button" className="speak-code-copy" onClick={onCopy}>
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre>
        <code>{code}</code>
      </pre>
    </div>
  );
}

export function SpeakingText({
  text,
  animate = false,
  isStreaming = false,
  className = "",
}: {
  text: string;
  animate?: boolean;
  isStreaming?: boolean;
  className?: string;
}) {
  const { visibleText, isRevealing, skipToEnd } = useSpeakingReveal(text, {
    animate,
    isStreaming,
  });
  const blocks = useMemo(() => parseMarkdownBlocks(visibleText), [visibleText]);

  return (
    <div
      className={`speak-root${isRevealing ? "" : " is-done"}${className ? ` ${className}` : ""}`}
      onClick={isRevealing ? skipToEnd : undefined}
      title={isRevealing ? "Click to show full reply immediately" : undefined}
    >
      {blocks.map((block, bIdx) => {
        const isLast = bIdx === blocks.length - 1;
        if (block.kind === "code") {
          return <CodeBlock key={bIdx} lang={block.lang} code={block.code} />;
        }
        if (block.kind === "heading") {
          return (
            <h4 key={bIdx} className="speak-h">
              {renderInlineMarkdown(block.text)}
            </h4>
          );
        }
        if (block.kind === "ordered") {
          return (
            <ol key={bIdx} className="speak-ol">
              {block.items.map((item, i) => (
                <li key={i} className="speak-li-num">
                  <span className="speak-num-badge" aria-hidden="true">
                    {item.num}
                  </span>
                  <span>{renderInlineMarkdown(item.text)}</span>
                </li>
              ))}
            </ol>
          );
        }
        if (block.kind === "unordered") {
          return (
            <ul key={bIdx} className="speak-ul">
              {block.items.map((item, i) => (
                <li key={i} className="speak-li-dot">
                  <span className="speak-dot" aria-hidden="true" />
                  <span>{renderInlineMarkdown(item)}</span>
                </li>
              ))}
            </ul>
          );
        }
        return (
          <p key={bIdx} className="speak-p">
            {renderInlineMarkdown(block.text)}
            {isRevealing && isLast && <span className="speak-caret" aria-hidden="true" />}
          </p>
        );
      })}
      {blocks.length === 0 && isRevealing && <span className="speak-caret" aria-hidden="true" />}
    </div>
  );
}
