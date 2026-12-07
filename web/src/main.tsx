import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { usePath } from "./router";
import "./styles.css";

// app.html is the web app (/app and below). The landing page is index.html, a plain page.
const AppShell = lazy(() => import("./app/AppShell"));

function Root() {
  const path = usePath();
  return (
    <Suspense fallback={<div className="boot" />}>
      <AppShell path={path} />
    </Suspense>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
