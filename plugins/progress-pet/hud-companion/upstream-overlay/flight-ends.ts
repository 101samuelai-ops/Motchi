// Measure the real HUD marks as the flight starts.
import { botKey } from "../bots/artwork";
import type { HUDRect } from "../geometry";
import type { HUDEdge } from "../model";
import type { HUDFlight } from "./flight-queue";
import {
  dockRoute,
  inward,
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

/** Anchor both ends to the marks belonging to this HUD surface. */
export function dockEnds(
  root: HTMLElement,
  flight: HUDFlight,
  strip: HUDRect,
  edge: HUDEdge,
) {
  const bounds = root.getBoundingClientRect();
  const marks = Array.from(root.querySelectorAll<HTMLElement>(
    ".hud-resting-strip [data-flight-mark], .motchi-notch-agents [data-flight-mark]",
  )).filter((element) => !element.closest("[data-hud-measurement]") && visible(element));
  const pet = root.parentElement?.querySelector<HTMLElement>(":scope > .motchi-dock-target");
  const mark = (source: string) => {
    if (source === "motchi") return pet && visible(pet) ? pet : null;
    const key = botKey(source);
    const exact = marks.find((element) => botKey(element.dataset.flightMark ?? "") === key);
    // The account's visible Gemini agy mark is used when the separate
    // Antigravity mark is absent. This only affects animation geometry.
    return exact ?? (key === "antigravity"
      ? marks.find((element) => element.dataset.flightMark === "gemini-agy") ?? null
      : null);
  };
  const sender = mark(flight.from);
  const receiver = mark(flight.to);
  const stripCenter = { x: strip.x + strip.width / 2, y: strip.y + strip.height / 2 };
  const box = (element: HTMLElement | null) => {
    if (!element)
      return {
        center: stripCenter,
        width: strip.width,
        height: strip.height,
        shelf: null,
      };
    const rect = element.getBoundingClientRect();
    return {
      center: {
        x: rect.left + rect.width / 2 - bounds.left,
        y: rect.top + rect.height / 2 - bounds.top,
      },
      width: rect.width,
      height: rect.height,
      shelf: element.closest(".hud-resting-strip")?.getBoundingClientRect(),
    };
  };
  const from = box(sender);
  const to = box(receiver);
  const size = craftSize(Math.max(from.width, from.height));
  const n = inward[edge];
  // Just outside the dock's inner edge, level with the mark.
  const inner = (center: Point, shelf: DOMRect | null | undefined) => {
    if (!shelf) return 0;
    const left = shelf.left - bounds.left;
    const top = shelf.top - bounds.top;
    if (n.x < 0) return center.x - left;
    if (n.x > 0) return left + shelf.width - center.x;
    if (n.y < 0) return center.y - top;
    return top + shelf.height - center.y;
  };
  const beside = (mark: ReturnType<typeof box>) => {
    const reach =
      Math.max((n.x ? mark.width : mark.height) / 2, inner(mark.center, mark.shelf)) +
      size.width * 0.5 + 6;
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

function visible(element: HTMLElement) {
  const { width, height } = element.getBoundingClientRect();
  const style = getComputedStyle(element);
  return width > 0 && height > 0 && style.visibility !== "hidden" && style.opacity !== "0";
}
