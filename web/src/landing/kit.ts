// Loads the design kit's scripts (copied into public/assets from the taste skill) in their order.
// They are plain files served as they are, so they go in as script tags, never through Vite.
const scripts = [
  "/assets/system.js",
  "/assets/motion/motion.js",
  "/assets/layout/layout.js",
  "/assets/diagrams/mount.js",
];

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
export {};
