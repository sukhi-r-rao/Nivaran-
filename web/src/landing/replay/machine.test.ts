import { describe, expect, it } from "vitest";
import { atEnd, dwell, initial, reduce, type ReplayState } from "./machine";

const run = (n = 5, play = true) => initial("r1", n, play);
const go = (s: ReplayState, ...types: string[]) =>
  types.reduce((acc, type) => reduce(acc, { type } as Parameters<typeof reduce>[1]), s);

describe("replay machine", () => {
  it("starts at the first step, playing when asked", () => {
    expect(run()).toMatchObject({ index: 0, playing: true, speed: 1 });
    expect(run(5, false).playing).toBe(false);
    expect(run(1).playing).toBe(false); // nothing to play
  });

  it("ticks to the end and stops there", () => {
    let s = run(3);
    s = go(s, "tick");
    expect(s).toMatchObject({ index: 1, playing: true });
    s = go(s, "tick");
    expect(s).toMatchObject({ index: 2, playing: false });
    expect(atEnd(s)).toBe(true);
    expect(go(s, "tick")).toEqual(s);
  });

  it("does not move on tick while paused", () => {
    const s = go(run(), "pause", "tick", "tick");
    expect(s.index).toBe(0);
  });

  it("steps back and forward within bounds, pausing", () => {
    let s = go(run(3), "prev");
    expect(s).toMatchObject({ index: 0, playing: false });
    s = go(s, "next", "next", "next", "next");
    expect(s.index).toBe(2);
    s = go(s, "prev");
    expect(s.index).toBe(1);
  });

  it("restarts, and play at the end starts over", () => {
    const end = go(run(3, false), "next", "next");
    expect(go(end, "play")).toMatchObject({ index: 0, playing: true });
    expect(go(end, "restart")).toMatchObject({ index: 0, playing: true });
    expect(go(run(3, false), "toggle").playing).toBe(true);
    expect(go(run(3), "toggle").playing).toBe(false);
  });

  it("seeks to a clamped step and pauses", () => {
    expect(reduce(run(4), { type: "seek", index: 2 })).toMatchObject({ index: 2, playing: false });
    expect(reduce(run(4), { type: "seek", index: 99 }).index).toBe(3);
    expect(reduce(run(4), { type: "seek", index: -3 }).index).toBe(0);
  });

  it("keeps the speed when another run loads", () => {
    let s = reduce(run(), { type: "speed", speed: 2 });
    s = reduce(s, { type: "load", run: "r2", count: 7 });
    expect(s).toMatchObject({ run: "r2", count: 7, index: 0, playing: false, speed: 2 });
  });

  it("gives long steps more time and scales with speed", () => {
    expect(dwell("attempt", 1)).toBeGreaterThan(dwell("tool", 1));
    expect(dwell("tool", 2)).toBe(dwell("tool", 1) / 2);
  });
});
