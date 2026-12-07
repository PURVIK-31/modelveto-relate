import { useEffect, useRef } from "react";
import cytoscape from "cytoscape";
import { Maximize2 } from "lucide-react";
import type { LineageGraph, LineageNode } from "../contracts/models";
import { nodeName, parseRevision, shortSha } from "../lib/format";

interface LineageGraphCanvasProps {
  graph: LineageGraph;
  selectedNodeId: string | null;
  highlightedPath: string[];
  onSelectNode: (nodeId: string) => void;
}

function canvasLabel(node: LineageNode): string {
  if (node.label === "ModelRevision") {
    const repo = parseRevision(String(node.props.repo_id ?? node.id));
    const name = repo.name.length > 34 ? `${repo.name.slice(0, 33)}…` : repo.name;
    const sha = shortSha(String(node.props.revision_sha ?? ""));
    const licenses = Array.isArray(node.props.licenses)
      ? (node.props.licenses as unknown[]).map(String)
      : [];
    const meta = [[repo.owner, sha && `@${sha}`].filter(Boolean).join(" "), licenses.join(", ")]
      .filter(Boolean)
      .join("\n");
    return meta ? `${name}\n${meta}` : name;
  }
  return nodeName(node, node.id);
}

export function LineageGraphCanvas({
  graph,
  selectedNodeId,
  highlightedPath,
  onSelectNode,
}: LineageGraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const palette = getComputedStyle(container);
    const ink = palette.getPropertyValue("--color-ink").trim() || "#252321";
    const muted = palette.getPropertyValue("--color-ink-3").trim() || "#65594f";
    const line = palette.getPropertyValue("--color-line-strong").trim() || "#d9cabe";
    const accent = palette.getPropertyValue("--mv-copper").trim() || "#984723";
    const pathSet = new Set(highlightedPath);
    const elements: cytoscape.ElementDefinition[] = [
      ...graph.nodes.map((node) => ({
        data: {
          id: node.id,
          label: canvasLabel(node),
          nodeType: node.label,
          verdict:
            typeof node.props.verdict === "string"
              ? node.props.verdict
              : typeof node.props.status === "string"
                ? node.props.status
                : "",
          target: node.props.target === true ? "yes" : "no",
          inPath: pathSet.has(node.id) ? "yes" : pathSet.size > 0 ? "off" : "no",
          selected: node.id === selectedNodeId ? "yes" : "no",
        },
      })),
      ...graph.edges.map((edge, idx) => {
        const onPath = pathSet.has(edge.source) && pathSet.has(edge.target);
        return {
        data: {
          id: `e-${idx}-${edge.source}-${edge.target}`,
          source: edge.source,
          target: edge.target,
          edgeType: edge.type,
          // Only the traced path displays relation labels.
          label: !onPath
            ? ""
            :
            typeof edge.props.relation === "string"
              ? edge.props.relation === "unknown"
                ? ""
                : edge.props.relation
              : edge.type === "DERIVED_FROM"
                ? ""
                : edge.type.toLowerCase().replace(/_/g, " "),
          inPath: onPath ? "yes" : pathSet.size > 0 ? "off" : "no",
        },
        };
      }),
    ];

    const cy = cytoscape({
      container,
      elements,
      minZoom: 0.3,
      maxZoom: 2.5,
      wheelSensitivity: 0.25,
      layout: {
        name: "breadthfirst",
        directed: true,
        padding: 40,
        avoidOverlap: true,
        // Keep the tree compact so labels render near 1:1 instead of being zoomed out.
        boundingBox: {
          x1: 0,
          y1: 0,
          w: Math.max(280, Math.min(container.clientWidth * 0.45, 480)),
          h: Math.max(200, Math.min(container.clientHeight * 0.5, 320)),
        },
      },
      style: [
        {
          selector: "node",
          style: {
            width: 16,
            height: 16,
            "background-color": "#ffffff",
            "border-color": muted,
            "border-width": 2,
            label: "data(label)",
            color: ink,
            "font-family": "Geist Variable, system-ui, sans-serif",
            "font-size": "14px",
            "font-weight": 500,
            "text-wrap": "wrap",
            "text-max-width": "200px",
            "text-background-color": "#ffffff",
            "text-background-opacity": 0.92,
            "text-background-padding": "2px",
            "text-valign": "center",
            "text-halign": "right",
            "text-margin-x": 10,
            "line-height": 1.35,
          },
        },
        {
          selector: 'node[nodeType = "Application"]',
          style: { shape: "round-rectangle", width: 18, height: 18, "background-color": ink, "border-color": ink },
        },
        {
          selector: 'node[nodeType = "DependencySlot"]',
          style: { shape: "diamond", "border-color": muted },
        },
        {
          selector: 'node[nodeType = "EvidenceGap"]',
          style: {
            shape: "diamond",
            width: 14,
            height: 14,
            "background-color": "#fffaeb",
            "border-color": "#a15c07",
            color: "#a15c07",
          },
        },
        { selector: 'node[target = "yes"]', style: { width: 22, height: 22, "border-width": 3, "border-color": ink } },
        { selector: 'node[verdict = "BLOCK"]', style: { "border-color": "#b42318", "background-color": "#fef3f2" } },
        { selector: 'node[verdict = "UNKNOWN"]', style: { "border-color": "#a15c07", "background-color": "#fffaeb" } },
        { selector: 'node[inPath = "yes"]', style: { "background-color": accent, "border-color": accent, "border-width": 2 } },
        { selector: 'node[inPath = "yes"][verdict = "BLOCK"]', style: { "background-color": "#b42318", "border-color": "#b42318", color: "#b42318" } },
        { selector: 'node[inPath = "off"]', style: { opacity: 0.55 } },
        { selector: 'edge[inPath = "off"]', style: { opacity: 0.5 } },
        {
          selector: 'node[selected = "yes"]',
          style: {
            "background-color": ink,
            "border-color": accent,
            "border-width": 4,
            width: 20,
            height: 20,
            "font-weight": 600,
          },
        },
        {
          selector: "edge",
          style: {
            width: 1.5,
            "line-color": line,
            "target-arrow-color": line,
            "target-arrow-shape": "triangle",
            "arrow-scale": 0.8,
            "curve-style": "bezier",
            label: "data(label)",
            color: muted,
            "font-family": "Geist Mono Variable, ui-monospace, monospace",
            "font-size": "11px",
            "text-rotation": "autorotate",
            "text-background-color": "#ffffff",
            "text-background-opacity": 1,
            "text-background-padding": "3px",
          },
        },
        {
          selector: 'edge[edgeType = "CONFLICTS_WITH"]',
          style: { "line-style": "dashed", "line-color": "#f04438", "target-arrow-shape": "none", color: "#b42318" },
        },
        {
          selector: 'edge[edgeType = "HAS_GAP"]',
          style: { "line-style": "dotted", "line-color": "#dc6803", "target-arrow-color": "#dc6803" },
        },
        {
          selector: 'edge[inPath = "yes"]',
          style: { width: 3, "line-color": accent, "target-arrow-color": accent, color: accent },
        },
      ],
    });

    cy.on("tap", "node", (evt) => onSelectNode(evt.target.id()));
    cy.on("mouseover", "node", () => (container.style.cursor = "pointer"));
    cy.on("mouseout", "node", () => (container.style.cursor = ""));

    const fitCapped = () => {
      cy.fit(undefined, 40);
      if (cy.zoom() > 1) {
        cy.zoom(1);
        cy.center();
      }
    };
    fitCapped();

    const ro =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(() => {
            cy.resize();
            fitCapped();
          });
    ro?.observe(container);

    cyRef.current = cy;
    return () => {
      ro?.disconnect();
      cy.destroy();
      cyRef.current = null;
    };
  }, [graph, highlightedPath, selectedNodeId, onSelectNode]);

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px] text-ink-3">
          <span className="workspace-display font-bold text-ink">
            Lineage <span className="tabular text-ink-3">· {graph.nodes.length} nodes</span>
          </span>
          <span className="inline-flex items-center gap-2">
            <i className="inline-block h-[3px] w-5 rounded-full bg-sky" aria-hidden="true" />
            Traced path
          </span>
          <span className="inline-flex items-center gap-2">
            <i className="inline-block h-0 w-5 border-t-2 border-dashed border-[#f04438]" aria-hidden="true" />
            Conflict
          </span>
          <span className="inline-flex items-center gap-2">
            <i className="inline-block h-0 w-5 border-t-2 border-dotted border-[#dc6803]" aria-hidden="true" />
            Evidence gap
          </span>
          {graph.truncated && <span className="text-unknown">Truncated</span>}
        </div>
        <button
          type="button"
          onClick={() => cyRef.current?.fit(undefined, 40)}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[13px] text-ink-2 transition-colors hover:bg-raised hover:text-ink"
        >
          <Maximize2 size={14} strokeWidth={1.5} aria-hidden="true" />
          Fit
        </button>
      </div>

      <div
        ref={containerRef}
        data-testid="lineage-cytoscape-canvas"
        aria-label="Interactive model ancestry graph"
        className="workspace-lineage-canvas min-h-0 w-full flex-1"
      />

      {/* Keyboard-accessible alternative to the canvas */}
      <div
        className="flex gap-1.5 overflow-x-auto border-t border-line px-4 py-3"
        role="group"
        aria-label="Graph nodes (keyboard accessible)"
      >
        {graph.nodes.map((node) => {
          const isSelected = node.id === selectedNodeId;
          const onPath = highlightedPath.includes(node.id);
          return (
            <button
              key={node.id}
              type="button"
              onClick={() => onSelectNode(node.id)}
              aria-pressed={isSelected}
              title={node.id}
              className={`inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md px-2 text-xs transition-colors ${
                isSelected
                  ? "bg-ink text-white"
                  : "text-ink-2 hover:bg-raised hover:text-ink"
              }`}
            >
              <i
                aria-hidden="true"
                className={`h-1.5 w-1.5 rounded-full ${onPath ? "bg-sky" : isSelected ? "bg-white" : "bg-ink-3/50"}`}
              />
              {nodeName(node, node.id)}
            </button>
          );
        })}
      </div>
    </div>
  );
}
