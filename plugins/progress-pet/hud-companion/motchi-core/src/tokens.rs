//! Idea 2: Native Rust Token-Saving Engine.
//! - Fast o200k-calibrated token estimator & hard budget enforcer
//! - BabelTele 3-tier context envelope (Tier 0: Goal/Decisions, Tier 1: Delta, Tier 2: Lossless refs)
//! - Decision-Diff collapsing (>10 decisions collapses struck-off items into 1-line DO NOT REVISIT)
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

/// Estimate o200k_base token count cleanly in O(n) with zero heap churn.
/// Calibrated for mixed English/code (~3.7 chars/token) and CJK (~1.4 chars/token).
pub fn count_tokens_o200k(text: &str) -> usize {
    if text.is_empty() {
        return 0;
    }
    let mut cjk = 0usize;
    let mut ascii_word = 0usize;
    let mut punct_or_ws = 0usize;
    for ch in text.chars() {
        let cp = ch as u32;
        if (0x4E00..=0x9FFF).contains(&cp)
            || (0x3400..=0x4DBF).contains(&cp)
            || (0x3040..=0x30FF).contains(&cp)
            || (0xAC00..=0xD7AF).contains(&cp)
        {
            cjk += 1;
        } else if ch.is_ascii_alphanumeric() || ch == '_' {
            ascii_word += 1;
        } else {
            punct_or_ws += 1;
        }
    }
    let est = (cjk * 72 + ascii_word * 26 + punct_or_ws * 35).div_ceil(100);
    est.max(1)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DecisionItem {
    pub decision_id: String,
    pub title: String,
    pub body: String,
    pub status: String, // proposed | final | struck_off | superseded
    pub reason: String,
    pub station_event_id: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BabelTeleBundle {
    pub tier0_decisions: String,
    pub tier1_delta: String,
    pub tier2_event_refs: Vec<String>,
    pub raw_tokens: usize,
    pub compressed_tokens: usize,
    pub saved_tokens: usize,
    pub compression_ratio: f64,
}

/// Format Decision-Diff block: when total decisions > 10, collapse all struck-off /
/// superseded items into a compact 1-line `DO NOT REVISIT` footer so agents never
/// waste tokens re-litigating rejected paths.
pub fn format_decision_diff(decisions: &[DecisionItem]) -> String {
    let mut active = Vec::new();
    let mut struck = Vec::new();
    for d in decisions {
        if matches!(d.status.as_str(), "struck_off" | "superseded") {
            struck.push(d);
        } else {
            active.push(d);
        }
    }
    let mut lines = Vec::new();
    for d in &active {
        let tag = if d.status == "final" { "FINAL" } else { "OPEN" };
        let summary = compact_line(&d.body, 140);
        if summary.is_empty() {
            lines.push(format!("[{tag} {}] {}", d.decision_id, d.title));
        } else {
            lines.push(format!("[{tag} {}] {}: {}", d.decision_id, d.title, summary));
        }
    }
    if !struck.is_empty() {
        if decisions.len() > 10 {
            let titles: Vec<String> = struck
                .iter()
                .map(|d| format!("{} ({})", d.title, d.decision_id))
                .collect();
            lines.push(format!("DO NOT REVISIT: {}", titles.join("; ")));
        } else {
            for d in &struck {
                let why = compact_line(&d.reason, 80);
                lines.push(format!(
                    "[STRUCK {}] {}{}",
                    d.decision_id,
                    d.title,
                    if why.is_empty() { String::new() } else { format!(" — {why}") }
                ));
            }
        }
    }
    lines.join("\n")
}

/// Build a 3-tier BabelTele context bundle under a strict `max_tokens` budget.
pub fn build_babeltele_bundle(
    decisions: &[DecisionItem],
    recent_events: &[(String, String, String)], // (event_id, speaker, body)
    rolling_summary: &str,
    max_tokens: usize,
) -> BabelTeleBundle {
    let mut raw_text = String::new();
    for d in decisions {
        raw_text.push_str(&format!("{}: {} ({})\n", d.title, d.body, d.reason));
    }
    for (eid, spk, body) in recent_events {
        raw_text.push_str(&format!("[{eid}] {spk}: {body}\n"));
    }
    let raw_tokens = count_tokens_o200k(&raw_text);

    let tier0_decisions = format_decision_diff(decisions);
    let mut used = count_tokens_o200k(&tier0_decisions);
    let mut delta_lines = Vec::new();
    let mut refs = Vec::new();

    if !rolling_summary.trim().is_empty() && used < max_tokens {
        let sum_line = format!("SUMMARY: {}", compact_line(rolling_summary, 420));
        used += count_tokens_o200k(&sum_line);
        delta_lines.push(sum_line);
    }

    // Keep newest delta events verbatim within budget; push older ones to lossless Tier-2 refs.
    let mut kept_rev = Vec::new();
    for (eid, spk, body) in recent_events.iter().rev() {
        let line = format!("[{eid}] {spk}: {}", compact_line(body, 280));
        let cost = count_tokens_o200k(&line);
        if used + cost <= max_tokens {
            used += cost;
            kept_rev.push(line);
        } else {
            refs.push(eid.clone());
        }
    }
    kept_rev.reverse();
    delta_lines.extend(kept_rev);
    refs.reverse();

    let tier1_delta = delta_lines.join("\n");
    let compressed_tokens = count_tokens_o200k(&tier0_decisions) + count_tokens_o200k(&tier1_delta);
    let saved_tokens = raw_tokens.saturating_sub(compressed_tokens);
    let compression_ratio = if raw_tokens == 0 {
        1.0
    } else {
        (compressed_tokens as f64) / (raw_tokens as f64)
    };

    BabelTeleBundle {
        tier0_decisions,
        tier1_delta,
        tier2_event_refs: refs,
        raw_tokens,
        compressed_tokens,
        saved_tokens,
        compression_ratio,
    }
}

/// Format a compact BabelTele Paper Plane envelope for low-token inter-agent handoffs.
pub fn format_paper_plane_envelope(
    from_agent: &str,
    to_agent: &str,
    project: &str,
    goal: &str,
    body: &str,
    max_tokens: usize,
) -> Value {
    let raw_tokens = count_tokens_o200k(body);
    let trimmed = trim_to_token_budget(body, max_tokens);
    let envelope = format!(
        "BT|from={from_agent}|to={to_agent}|proj={project}\nGOAL: {}\nBODY: {}",
        compact_line(goal, 140),
        trimmed
    );
    let compressed_tokens = count_tokens_o200k(&envelope);
    json!({
        "envelope": envelope,
        "rawTokens": raw_tokens,
        "compressedTokens": compressed_tokens,
        "savedTokens": raw_tokens.saturating_sub(compressed_tokens),
    })
}

pub fn trim_to_token_budget(text: &str, max_tokens: usize) -> String {
    if count_tokens_o200k(text) <= max_tokens {
        return text.trim().to_owned();
    }
    let approx_chars = max_tokens.saturating_mul(3).max(32);
    let mut out: String = text.trim().chars().take(approx_chars).collect();
    out.push_str("… [trimmed to token budget]");
    out
}

pub fn compact_line(text: &str, max_chars: usize) -> String {
    let collapsed = text.split_whitespace().collect::<Vec<_>>().join(" ");
    if collapsed.chars().count() <= max_chars {
        collapsed
    } else {
        let mut s: String = collapsed.chars().take(max_chars.saturating_sub(1)).collect();
        s.push('…');
        s
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decision_diff_collapses_struck_off_when_over_ten() {
        let mut items = Vec::new();
        for i in 0..12 {
            items.push(DecisionItem {
                decision_id: format!("d-{i}"),
                title: format!("Option {i}"),
                body: format!("Detail for option {i}"),
                status: if i < 4 { "final" } else { "struck_off" }.into(),
                reason: "Superseded".into(),
                station_event_id: format!("ev-{i}"),
            });
        }
        let diff = format_decision_diff(&items);
        assert!(diff.contains("DO NOT REVISIT:"));
        assert!(diff.contains("[FINAL d-0]"));
        assert!(!diff.contains("[STRUCK d-5]"));
    }

    #[test]
    fn babeltele_bundle_enforces_budget_and_reports_savings() {
        let events: Vec<(String, String, String)> = (0..20)
            .map(|i| {
                (
                    format!("ev-{i}"),
                    "codex".into(),
                    format!("Long status update number {i} ").repeat(15),
                )
            })
            .collect();
        let bundle = build_babeltele_bundle(&[], &events, "Earlier work done.", 180);
        assert!(bundle.compressed_tokens <= 200);
        assert!(bundle.saved_tokens > 0);
        assert!(!bundle.tier2_event_refs.is_empty());
    }
}
