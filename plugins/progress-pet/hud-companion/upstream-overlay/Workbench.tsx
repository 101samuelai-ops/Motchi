// Lightweight wrapper mounting the modular v3 Front Desk (replaces 235 KB legacy monolith).
import { FrontDeskV3 } from "./ui-modules";

export function Workbench({
  request,
  compactBubble = false,
}: {
  request: (method: string, params?: unknown) => Promise<unknown>;
  compactBubble?: boolean;
}) {
  return <FrontDeskV3 request={request} compactBubble={compactBubble} />;
}
