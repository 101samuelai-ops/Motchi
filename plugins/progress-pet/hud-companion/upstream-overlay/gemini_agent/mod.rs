//! Gemini (Gemini.app + Gemini CLI).
//! Reads only Gemini CLI's own session files under `~/.gemini/tmp/*/chats/`
//! and strictly excludes `~/.gemini/antigravity*` so Antigravity and Gemini
//! token usage never mix.
pub mod transcript;

use crate::{Agent, Discovery, Location, Source};

static SOURCES: [Source; 1] = [Source {
    reads_as: "gemini",
    location: Location::home(&["GEMINI_CLI_HOME"], &[".gemini"], "tmp"),
}];

static DISCOVERY: Discovery = Discovery {
    storage: &[
        Location::home(&["GEMINI_CLI_HOME"], &[".gemini"], "tmp"),
        Location::home(&["GEMINI_CLI_HOME"], &[".gemini"], "tasks"),
    ],
    settings: &[
        Location::home(&["GEMINI_CLI_HOME"], &[".gemini"], "settings.json"),
        Location::home(&["GEMINI_CLI_HOME"], &[".gemini"], "google_accounts.json"),
    ],
    sessions: &[Location::home(&["GEMINI_CLI_HOME"], &[".gemini"], "tmp")],
    commands: &["gemini"],
    apps: &["Gemini"],
    bundles: &["com.google.GeminiMacOS"],
    ..Discovery::NONE
};

pub static AGENT: Agent = Agent {
    id: "gemini",
    name: "Gemini",
    sessions: true,
    hooks: None,
    observer: None,
    channel: None,
    program: Some("gemini"),
    replies: None,
    turns: None,
    items: None,
    sources: crate::everywhere(&SOURCES),
    discovery: &DISCOVERY,
};
