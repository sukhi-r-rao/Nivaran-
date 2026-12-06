// Scene state: plain numbers (0..1) that GSAP tweens and the 3D scene reads every frame.
export type GraphState = {
  intro: number; //  nodes fly in and the lights come up
  fault: number; //  the failing function turns red
  scan: number; //   a retrieval scan sweeps through the graph (0 -> 1 = bottom -> top)
  rank: number; //   the top-5 suspects light up with their ranks
  focus: number; //  the camera moves to the suspect
  tests: number; //  test dots appear and are filled in, one by one
  failDot: number; // the first attempt: one test dot is red
  heal: number; //   the function is repaired (champagne) and the red is gone
  wave: number; //   the success ring spreads out from the repaired function
  spin: number; //   idle rotation speed
};

export const makeState = (s: Partial<GraphState> = {}): GraphState => ({
  intro: 0,
  fault: 0,
  scan: 0,
  rank: 0,
  focus: 0,
  tests: 0,
  failDot: 0,
  heal: 0,
  wave: 0,
  spin: 1,
  ...s,
});

/** The finished repair, for reduced motion and static views. */
export const healedState = (): GraphState =>
  makeState({ intro: 1, fault: 1, scan: 1, rank: 0, focus: 0, tests: 1, failDot: 0, heal: 1, wave: 1, spin: 0.4 });
