import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { hero, links } from "../content";
import { gsap, prefersReducedMotion, scrollToHash, useMedia } from "../lib/motion";
import { linkProps } from "../router";
import { healedState, makeState } from "../three/state";
import { Scene } from "./Scene";

export function Hero() {
  const root = useRef<HTMLElement>(null);
  const state = useMemo(() => (prefersReducedMotion() ? healedState() : makeState()), []);
  const [lines, setLines] = useState(prefersReducedMotion() ? hero.terminal.length : 0);
  const [ready, setReady] = useState(false);
  const tl = useRef<gsap.core.Timeline | null>(null);
  const mobile = useMedia("(max-width: 860px)");

  // Text entrance.
  useEffect(() => {
    if (prefersReducedMotion() || !root.current) return;
    const ctx = gsap.context(() => {
      gsap.from(".hero-line > span", { yPercent: 110, duration: 1.3, ease: "expo.out", stagger: 0.12, delay: 0.15 });
      gsap.from(".hero-fade", { opacity: 0, y: 18, duration: 1.1, ease: "expo.out", stagger: 0.08, delay: 0.55 });
    }, root);
    return () => ctx.revert();
  }, []);

  // The repair, played once the 3D scene has loaded.
  const play = useCallback(() => {
    if (prefersReducedMotion()) return;
    tl.current?.kill();
    Object.assign(state, makeState({ intro: state.intro }));
    setLines(0);
    const t = gsap.timeline();
    t.to(state, { intro: 1, duration: 2.4, ease: "power3.out" }, 0)
      .call(() => setLines(1), [], 0.4)
      .to(state, { fault: 1, duration: 0.6, ease: "power2.out" }, 1.6)
      .call(() => setLines(2), [], 1.8)
      .to(state, { scan: 1, duration: 1.5, ease: "power1.inOut" }, 2.8)
      .to(state, { rank: 1, duration: 0.6 }, 3.6)
      .call(() => setLines(3), [], 3.8)
      .to(state, { focus: 1, rank: 0.35, duration: 1.2, ease: "power2.inOut" }, 4.6)
      .set(state, { failDot: 1 }, 5.0)
      .to(state, { tests: 1, duration: 1.1, ease: "none" }, 5.2)
      .call(() => setLines(4), [], 6.3)
      .set(state, { tests: 0, failDot: 0 }, 6.9)
      .to(state, { tests: 1, duration: 0.9, ease: "none" }, 7.0)
      .to(state, { heal: 1, duration: 0.9, ease: "power2.out" }, 7.9)
      .to(state, { wave: 1, duration: 1.6, ease: "power2.out" }, 7.9)
      .call(() => setLines(5), [], 8.0)
      .to(state, { focus: 0, rank: 0, tests: 0, duration: 1.6, ease: "power2.inOut" }, 9.4)
      .to(state, { spin: 1, duration: 1 }, 9.4);
    tl.current = t;
  }, [state]);

  useEffect(() => {
    if (ready) play();
    return () => {
      tl.current?.kill();
    };
  }, [ready, play]);

  return (
    <section ref={root} className="hero on-dark" aria-labelledby="hero-title">
      <div className="grain" />
      <Scene
        className="hero-scene"
        state={state}
        label={hero.sceneLabel}
        interactive={!mobile}
        shiftX={mobile ? 0 : 0.2}
        compact={mobile}
        onReady={() => setReady(true)}
      />
      <div className="hero-glow" aria-hidden />
      <div className="wrap hero-inner">
        <div className="hero-copy">
          <p className="eyebrow-line hero-fade">{hero.kicker}</p>
          <h1 id="hero-title" className="hero-title font-display">
            <span className="hero-line">
              <span>{hero.title[0]}</span>
            </span>
            <span className="hero-line">
              <span>
                <em>{hero.title[1]}</em>
              </span>
            </span>
          </h1>
          <p className="hero-text hero-fade">{hero.text}</p>
          <div className="hero-ctas hero-fade">
            <a className="btn btn-primary" {...linkProps(links.app)}>
              {hero.primary}
              <Arrow />
            </a>
            <a
              className="btn btn-ghost"
              href="#how"
              onClick={(e) => {
                e.preventDefault();
                scrollToHash("#how");
              }}
            >
              {hero.secondary}
            </a>
          </div>
        </div>

        <div className="terminal hero-fade" aria-live="polite">
          <div className="terminal-bar">
            <span />
            <span />
            <span />
            <p>nivaran · repair</p>
            {!prefersReducedMotion() && (
              <button type="button" className="terminal-replay" onClick={play} disabled={!ready}>
                Replay
              </button>
            )}
          </div>
          <div className="terminal-body mono">
            {hero.terminal.map((l, i) => (
              <p key={i} className={`t-${l.c} ${i < lines ? "on" : ""}`} aria-hidden={i >= lines}>
                {l.t}
              </p>
            ))}
            {lines < hero.terminal.length && <span className="caret" />}
          </div>
        </div>

        <dl className="hero-facts hero-fade">
          {hero.facts.map((f) => (
            <div key={f.k}>
              <dt>{f.k}</dt>
              <dd>{f.v}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

export function Arrow() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden>
      <path d="M3 8h10M9 4l4 4-4 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
