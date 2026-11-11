import { useEffect, useState } from "react";
import type { AppExtensionPage } from "@agent-hud/app/extension";
import { Footnote, Page, Row, Section, SmallButton } from "@agent-hud/app/extension";

function Companion({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const [status, setStatus] = useState<any>(null);
  const [error, setError] = useState("");
  useEffect(() => { let active = true; request("motchi.status").then(value => { if (active) setStatus(value); }).catch(e => { if(active) setError(String(e)); }); return () => { active = false; }; }, [request]);
  return <Page>
    <Section title="Conversation"><Row title="Talk with Motchi" subtitle="Wake-name voice, project progress and confirmed task additions use your existing companion.">
      <SmallButton disabled={!status?.installed} onClick={() => { setError(""); void request("motchi.open").catch(e => setError(String(e))); }}>Open Motchi</SmallButton>
    </Row><Footnote>The companion keeps one microphone owner and its saved Pause setting. This window does not start a second recorder.</Footnote></Section>
    {error && <Footnote>{error}</Footnote>}
    <Section title="Agent HUD"><Footnote>Sessions, statistics, quotas, display controls and supported agent plugins use the original Agent HUD runtime. Missing account data remains unavailable. Agent actions require their supported connection and your settings.</Footnote></Section>
  </Page>;
}

export const motchiPages: AppExtensionPage[] = [{ id: "motchi", title: "Motchi", group: "app", before: "general", description: "Voice and project companion", render: context => <Companion request={context.request} /> }];
