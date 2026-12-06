import { useEffect } from "react";
import { ScrollTrigger, startSmoothScroll } from "../lib/motion";
import { Hero } from "./Hero";
import { Story } from "./Story";
import { AppPreview, Benchmarks, Footer, Modes, Nav, Problem, Results, Safety, Start } from "./Sections";
import "./landing.css";

export default function Landing() {
  useEffect(() => {
    document.title = "Nivaran · Test-verified bug repair for Python";
    const stop = startSmoothScroll();
    document.fonts?.ready.then(() => ScrollTrigger.refresh());
    return stop;
  }, []);
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <Nav />
      <main id="main">
        <div id="top" />
        <Hero />
        <Benchmarks />
        <Problem />
        <Story />
        <Modes />
        <AppPreview />
        <Results />
        <Safety />
        <Start />
      </main>
      <Footer />
    </>
  );
}
