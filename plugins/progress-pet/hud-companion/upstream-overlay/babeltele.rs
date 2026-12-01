//! Agent-facing form of explicitly labelled Paper Plane fields.
const FIELDS: &str = include_str!("babeltele_fields.tsv");

pub(super) fn encode(text: &str) -> Option<String> {
    if text.starts_with("S[") || text.starts_with("@[")
        || text.contains("```") || text.contains("~~~") || text.contains('\r')
    {
        return None;
    }
    let mut aliases = Vec::new();
    let mut lines = Vec::new();
    for line in text.split('\n') {
        let field = line.split_once(": ").and_then(|(label, value)| {
            let (_, alias) = FIELDS.lines().filter_map(|rule| rule.split_once('\t'))
                .find(|(name, _)| *name == label && !value.is_empty())?;
            Some((label, alias, value))
        });
        if let Some((label, alias, value)) = field {
            if !aliases.contains(&(alias, label)) {
                aliases.push((alias, label));
            }
            lines.push(format!("{alias}={value}"));
        } else {
            lines.push(line.to_owned());
        }
    }
    if aliases.is_empty() {
        return None;
    }
    let legend = aliases.iter().map(|(alias, label)| format!("{alias}={label}"))
        .collect::<Vec<_>>().join(",");
    Some(format!("@[{legend}]\n{}", lines.join("\n")))
}

#[cfg(test)]
mod tests {
    use super::encode;

    #[test]
    fn encodes_fields_and_preserves_exact_values() {
        assert_eq!(
            encode("Goal: Verify\nRevision: b95d4b2\nAcceptance criteria: 42 exact matches").as_deref(),
            Some("@[G=Goal,Rev=Revision,AC=Acceptance criteria]\nG=Verify\nRev=b95d4b2\nAC=42 exact matches"),
        );
        assert_eq!(encode("```\nGoal: fixture\n```"), None);
        assert_eq!(encode("S[Review]\nx"), None);
    }
}
