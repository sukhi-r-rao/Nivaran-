import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { usePath } from "./router";
import "./styles.css";

const Landing = lazy(() => import("./landing/Landing"));
const AppShell = lazy(() => import("./app/AppShell"));

function Root() {
  const path = usePath();
  const inApp = path === "/app" || path.startsWith("/app/");
  return <Suspense fallback={<div className="boot" />}>{inApp ? <AppShell path={path} /> : <Landing />}</Suspense>;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
