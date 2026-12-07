import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../App";

describe("App routes", () => {
  afterEach(() => window.history.pushState(null, "", "/"));

  it("shows the landing page at / and opens the workspace at /app via Start now", () => {
    window.history.pushState(null, "", "/");
    render(<App />);

    expect(screen.getByRole("heading", { level: 1, name: /Trust the lineage, not the label/i })).toBeInTheDocument();
    const starts = screen.getAllByRole("link", { name: "Start now" });
    expect(starts.length).toBeGreaterThan(0);
    for (const a of starts) expect(a).toHaveAttribute("href", "/app");
    // Honesty caveat stays on the marketing surface too.
    expect(screen.getAllByText(/not legal advice/i).length).toBeGreaterThan(0);

    fireEvent.click(starts[0]);
    expect(window.location.pathname).toBe("/app");
    expect(screen.getByTestId("run-audit-btn")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Demo app" })).toBeInTheDocument();
  });

  it("deep-links straight to the workspace at /app", () => {
    window.history.pushState(null, "", "/app");
    render(<App />);
    expect(screen.getByTestId("run-audit-btn")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Start now" })).not.toBeInTheDocument();
  });
});
