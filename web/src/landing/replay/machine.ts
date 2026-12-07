// The replay's state machine: which run, which step, playing or not, at what speed.
// Pure (no DOM, no timers) so it can be tested; the view drives it with tick() on a timer.

export const SPEEDS = [0.5, 1, 2] as const;
export type Speed = (typeof SPEEDS)[number];

export interface ReplayState {
  run: string;
  /** steps in the loaded run */
  count: number;
  /** the step shown, 0 .. count-1 */
  index: number;
  playing: boolean;
  speed: Speed;
}

export type Action =
  | { type: "load"; run: string; count: number; play?: boolean }
  | { type: "play" }
  | { type: "pause" }
  | { type: "toggle" }
  | { type: "next" }
  | { type: "prev" }
  | { type: "restart" }
  | { type: "seek"; index: number }
  | { type: "speed"; speed: Speed }
  | { type: "tick" };

export const initial = (run: string, count: number, play = true): ReplayState => ({
  run,
  count,
  index: 0,
  playing: play && count > 1,
  speed: 1,
});

const clamp = (i: number, count: number) => Math.max(0, Math.min(count - 1, i));
export const atEnd = (s: ReplayState) => s.index >= s.count - 1;

export function reduce(s: ReplayState, a: Action): ReplayState {
  switch (a.type) {
    case "load":
      return { ...initial(a.run, a.count, a.play ?? false), speed: s.speed };
    case "play":
      // playing from the last step starts over, like a video player
      return atEnd(s) ? { ...s, index: 0, playing: s.count > 1 } : { ...s, playing: s.count > 1 };
    case "pause":
      return { ...s, playing: false };
    case "toggle":
      return reduce(s, { type: s.playing ? "pause" : "play" });
    case "next":
      return { ...s, index: clamp(s.index + 1, s.count), playing: false };
    case "prev":
      return { ...s, index: clamp(s.index - 1, s.count), playing: false };
    case "restart":
      return { ...s, index: 0, playing: s.count > 1 };
    case "seek":
      return { ...s, index: clamp(a.index, s.count), playing: false };
    case "speed":
      return { ...s, speed: a.speed };
    case "tick": {
      if (!s.playing) return s;
      const index = clamp(s.index + 1, s.count);
      return { ...s, index, playing: index < s.count - 1 };
    }
  }
}

/** How long a step stays on screen while playing, in ms. */
export function dwell(kind: string, speed: Speed): number {
  const base = kind === "attempt" || kind === "verdict" || kind === "rank" ? 3200 : 2200;
  return Math.round(base / speed);
}
