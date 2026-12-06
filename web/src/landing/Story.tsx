import { useEffect, useMemo, useRef, useState } from "react";
import { story } from "../content";
import { gsap, ScrollTrigger, useMedia, useReducedMotion } from "../lib/motion";
import { healedState, makeState } from "../three/state";
import { Scene } from "./Scene";

const STAGES = story.stages.length;

export function Story() {
  const reduced = useReducedMotion();
  return reduced ? <StackedStory /> : <PinnedStory />;
}

function CodeLine({ code, tone }: { code: string; tone: string }) {
  return (
    <pre className={`story-code tone-${tone}`}>
      {code.split("\n").map((l, i) => (
        <span key={i} className={tone === "diff" ? (l.startsWith("+") ? "d-add" : "d-del") : undefined}>
          {l}
          {"\n"}
        </span>
      ))}
    </pre>
  );
}

function PinnedStory() {
  const section = useRef<HTMLElement>(null);
  const state = useMemo(() => makeState({ intro: 1, spin: 0.8 }), []);
  const [active, setActive] = useState(0);
  const mobile = useMedia("(max-width: 860px)");

  useEffect(() => {
    const el = section.current;
    if (!el) return;
    const ctx = gsap.context(() => {
      const s = state;
      const tl = gsap.timeline({ defaults: { ease: "none" } });
      // One unit of timeline per stage.
      tl.to(s, { fault: 1, duration: 0.6 }, 0.1)
        .to(s, { spin: 1.6, duration: 0.8 }, 1.0)
        .to(s, { spin: 0.6, duration: 0.4 }, 1.8)
        .to(s, { scan: 1, duration: 0.7 }, 2.0)
        .to(s, { rank: 1, duration: 0.3 }, 2.55)
        .to(s, { focus: 1, rank: 0.4, duration: 0.6, ease: "power1.inOut" }, 3.05)
        .set(s, { failDot: 1 }, 4.0)
        .to(s, { tests: 1, duration: 0.45 }, 4.02)
        .set(s, { tests: 0, failDot: 0 }, 4.5)
        .to(s, { tests: 1, duration: 0.45 }, 4.52)
        .to(s, { heal: 1, duration: 0.35 }, 5.05)
        .to(s, { wave: 1, duration: 0.6 }, 5.05)
        .to(s, { focus: 0.35, rank: 0, duration: 0.6 }, 5.3)
        .to({}, { duration: 0.1 }, 5.9);
      ScrollTrigger.create({
        trigger: el,
        start: "top top",
        end: `+=${STAGES * 85}%`,
        pin: true,
        scrub: 0.8,
        animation: tl,
        onUpdate: (st) => setActive(Math.min(STAGES - 1, Math.floor(st.progress * STAGES * 0.999))),
      });
    }, el);
    return () => ctx.revert();
  }, [state]);

  const stage = story.stages[active];
  return (
    <section ref={section} id="how" className="story on-dark" aria-labelledby="story-title">
      <div className="grain" />
      <Scene className="story-scene" state={state} label="The repair, step by step, in the code constellation." compact={mobile} shiftX={mobile ? 0 : 0.2} />
      <div className="wrap story-inner">
        <div className="story-copy">
          <p className="eyebrow-line">{story.kicker}</p>
          <h2 id="story-title" className="story-title font-display">
            {story.title}
          </h2>
          <ol className="story-steps" aria-label="Steps">
            {story.stages.map((s, i) => (
              <li key={s.n} className={i === active ? "on" : i < active ? "done" : ""} aria-current={i === active ? "step" : undefined}>
                <span className="mono">{s.n}</span>
                {s.title}
              </li>
            ))}
          </ol>
          <div className="story-card" key={active}>
            <p className="story-card-n mono">
              {stage.n} / 0{STAGES}
            </p>
            <h3 className="font-display">{stage.title}</h3>
            <p>{stage.text}</p>
            <CodeLine code={stage.code} tone={stage.tone} />
          </div>
        </div>
      </div>
      <div className="story-progress" aria-hidden>
        <span style={{ transform: `scaleY(${(active + 1) / STAGES})` }} />
      </div>
    </section>
  );
}

function StackedStory() {
  const state = useMemo(() => healedState(), []);
  return (
    <section id="how" className="story story-stacked on-dark" aria-labelledby="story-title">
      <div className="wrap">
        <p className="eyebrow-line">{story.kicker}</p>
        <h2 id="story-title" className="story-title font-display">
          {story.title}
        </h2>
        <Scene className="stacked-scene" state={state} label="The repaired function glows gold in the code constellation." labels={false} />
        <ol className="stacked-list">
          {story.stages.map((s) => (
            <li key={s.n}>
              <p className="story-card-n mono">{s.n}</p>
              <h3 className="font-display">{s.title}</h3>
              <p>{s.text}</p>
              <CodeLine code={s.code} tone={s.tone} />
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
