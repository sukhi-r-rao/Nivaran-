// Loads the design kit's scripts (copied into public/assets from the taste skill) in their order.
// They are plain files served as they are, so they go in as script tags, never through Vite.
// The diagram renderer is the heaviest, so it waits until a diagram is about to scroll into view.
const scripts = ["/assets/system.js", "/assets/motion/motion.js", "/assets/layout/layout.js"];
const LAZY = "/assets/diagrams/mount.js";

function load(src: string): Promise<void> {
  return new Promise((done) => {
    const s = document.createElement("script");
    s.type = "module";
    s.src = src;
    s.onload = s.onerror = () => done();
    document.body.append(s);
  });
}

for (const src of scripts) await load(src);

const diagrams = [...document.querySelectorAll("[data-diagram]")];
if (diagrams.length) {
  const io = new IntersectionObserver(
    (entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      io.disconnect();
      void load(LAZY);
    },
    { rootMargin: "600px 0px" },
  );
  for (const d of diagrams) io.observe(d);
}
export {};
