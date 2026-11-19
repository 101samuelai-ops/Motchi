// Where a flight happens, measured as it starts: beside the sender's and the
// receiver's marks on a dock, or beside the robots around the notch.
import { botKey } from "../bots/artwork";
import type { HUDRect } from "../geometry";
import type { HUDEdge } from "../model";
import type { HUDFlight } from "./flight-queue";
import {
  dockRoute,
  inward,
  notchRoute,
  type NotchStage,
  type Point,
} from "./flight-route";

/** The craft's width and its envelope's height, from the marks' size. */
export const craftSize = (mark: number) => {
  const width = Math.round(Math.min(32, Math.max(18, mark * 0.6)));
  return { width, height: Math.round(width * 0.72) };
};

/** Where a flight happens: the route's ends beside the two marks, the marks
 * (or robots) themselves, and the elements that play the marks' part. */
export interface Ends {
  start: Point;
  end: Point;
  from: Point;
  to: Point;
  route: ReturnType<typeof dockRoute>;
  sender: Element | null;
  receiver: Element | null;
}

/** Around the notch: from beside the sender's robot, under the notch, to beside the receiver's. */
export function notchEnds(stage: NotchStage, flight: HUDFlight) {
  const size = craftSize(34);
  const below = (robot: Point) => ({
    x: robot.x,
    y: stage.top + stage.height + size.height / 2 + 6,
  });
  const [from, to] = flight.fromLeft
    ? [stage.left, stage.right]
    : [stage.right, stage.left];
  const start = below(from);
  const end = below(to);
  return {
    size,
    ends: {
      start,
      end,
      from,
      to,
      route: notchRoute(start, end, stage.dip),
      sender: null,
      receiver: null,
    },
  };
}

/** On a dock: beside the sender's mark and the receiver's, both found where the strip drew them. */
export function dockEnds(
  root: HTMLElement,
  flight: HUDFlight,
  strip: HUDRect,
  edge: HUDEdge,
) {
  const bounds = root.getBoundingClientRect();
  // The whole mark (its ring included), not the logo inside it.
  const mark = (source: string) => {
    const logo = [
      ...root.querySelectorAll<HTMLElement>(
        `.hud-resting-strip [data-bot-source="${botKey(source)}"]`,
      ),
    ].find((element) => !element.closest("[data-hud-measurement]"));
    return logo?.closest<HTMLElement>(".hud-agent-mark") ?? logo ?? null;
  };
  const sender = mark(flight.from);
  const receiver = mark(flight.to);
  // Cooperative agents may have no quota tile, and two chats may share one
  // provider mark. Give this flight two labelled ends instead of a zero-distance
  // flight at the strip centre. Existing visible marks keep their original route.
  if (!sender || !receiver || sender === receiver) {
    const n = inward[edge], horizontal = edge === "top" || edge === "bottom";
    const clamp = (v:number, max:number) => Math.max(28, Math.min(max-28,v));
    const center = { x:clamp(strip.x+strip.width/2+n.x*64,bounds.width), y:clamp(strip.y+strip.height/2+n.y*64,bounds.height) };
    const reach = Math.min(68, (horizontal?bounds.width:bounds.height)/4);
    const point = (sign:number) => ({ x:clamp(center.x+(horizontal?reach*sign:0),bounds.width), y:clamp(center.y+(horizontal?0:reach*sign),bounds.height) });
    const from=point(flight.fromLeft?-1:1),to=point(flight.fromLeft?1:-1);
    const start={x:from.x+n.x*30,y:from.y+n.y*30},end={x:to.x+n.x*30,y:to.y+n.y*30};
    return {size:craftSize(44),ends:{from,to,start,end,route:dockRoute(start,end,edge,bounds,18),sender:null,receiver:null}};
  }
  const shelf = (sender ?? receiver)
    ?.closest(".hud-resting-strip")
    ?.getBoundingClientRect();
  const box = (element: HTMLElement | null) => {
    if (!element)
      return {
        center: {
          x: strip.x + strip.width / 2,
          y: strip.y + strip.height / 2,
        },
        side: Math.min(strip.width, strip.height),
      };
    const rect = element.getBoundingClientRect();
    return {
      center: {
        x: rect.left + rect.width / 2 - bounds.left,
        y: rect.top + rect.height / 2 - bounds.top,
      },
      side: Math.max(rect.width, rect.height),
    };
  };
  const from = box(sender);
  const to = box(receiver);
  const size = craftSize(from.side);
  const n = inward[edge];
  // Just outside the dock's inner edge, level with the mark.
  const inner = (center: Point) => {
    if (!shelf) return 0;
    const left = shelf.left - bounds.left;
    const top = shelf.top - bounds.top;
    if (n.x < 0) return center.x - left;
    if (n.x > 0) return left + shelf.width - center.x;
    if (n.y < 0) return center.y - top;
    return top + shelf.height - center.y;
  };
  const beside = (mark: { center: Point; side: number }) => {
    const reach =
      Math.max(mark.side / 2, inner(mark.center)) + size.width * 0.5 + 6;
    return {
      x: mark.center.x + n.x * reach,
      y: mark.center.y + n.y * reach,
    };
  };
  const start = beside(from);
  const end = beside(to);
  return {
    size,
    ends: {
      start,
      end,
      from: from.center,
      to: to.center,
      route: dockRoute(
        start,
        end,
        edge,
        { width: bounds.width, height: bounds.height },
        size.width,
      ),
      sender,
      receiver,
    },
  };
}
