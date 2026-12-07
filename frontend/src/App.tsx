import { useEffect, useState } from "react";
import { Landing } from "./components/Landing";
import { WorkflowWorkspace } from "./components/WorkflowWorkspace";

// Two routes without a router dependency: "/" is the landing page, "/app" the workspace.
// Vercel rewrites every path to index.html, so deep links to /app work.
function isWorkspacePath(pathname: string) {
  return pathname === "/app" || pathname.startsWith("/app/");
}

export function App() {
  const [path, setPath] = useState(() => window.location.pathname);

  useEffect(() => {
    const onPop = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    document.title = isWorkspacePath(path)
      ? "ModelVeto · Workspace"
      : "ModelVeto · Trust the lineage, not the label";
  }, [path]);

  if (isWorkspacePath(path)) {
    return <WorkflowWorkspace initialMode="live" />;
  }

  return (
    <Landing
      onStart={() => {
        window.history.pushState(null, "", "/app");
        setPath("/app");
        window.scrollTo(0, 0);
      }}
    />
  );
}

export default App;
