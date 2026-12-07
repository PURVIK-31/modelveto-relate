import { ArrowDown, ArrowUpRight, FileCheck2, GitBranch, RotateCcw, ScanSearch } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { MouseEvent } from "react";
import type { LineageScene } from "./landingLineageScene";
import "./Landing.css";

interface LandingProps {
  onStart: () => void;
}

const EVIDENCE = [
  {
    label: "Artifact",
    caption: "The GGUF and its declared license",
    name: "OneLLM Doey V1 Q8_0 GGUF",
    repo: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF",
    revision: "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
    license: "apache-2.0",
    description: "The model card and GGUF header both declare Apache 2.0.",
  },
  {
    label: "Fine-tune",
    caption: "The model it was derived from",
    name: "OneLLM Doey V1",
    repo: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it",
    revision: "74f1e86e74e2f2d23176df07281d66eb5ba2b16a",
    license: "apache-2.0",
    description: "The artifact’s card names this fine-tune. Its card points upstream to Meta Llama.",
  },
  {
    label: "Foundation",
    caption: "The upstream model and license",
    name: "Meta Llama 3.2 1B Instruct",
    repo: "meta-llama/Llama-3.2-1B-Instruct",
    revision: "9213176726f574b556790deb65791e0c5aa438b6",
    license: "llama3.2",
    description: "The upstream Llama license falls outside the audited policy’s allowlist.",
  },
];

const AUTO_STEP_MS = 1600;

const WORKFLOW = [
  { icon: ScanSearch, name: "Audit", text: "Check a pinned dependency or application against your policy." },
  { icon: GitBranch, name: "Explain", text: "Trace the verdict back to the model card or GGUF header that supports it." },
  { icon: RotateCcw, name: "Replace", text: "Find candidates and simulate a swap in a Relate transaction that rolls back." },
  { icon: FileCheck2, name: "Verify", text: "Export a portable certificate and recompute its verdict offline." },
];

function goStart(event: MouseEvent<HTMLAnchorElement>, onStart: () => void) {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
  event.preventDefault();
  onStart();
}

function LineageArt({ stage, onSelect }: {
  stage: number; onSelect: (stage: number) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const scene = useRef<LineageScene | null>(null);
  const latestStage = useRef(stage);

  useEffect(() => {
    const container = host.current;
    if (!container) return;
    let mounted = true;
    void import("./landingLineageScene").then(({ createLineageScene }) => {
      if (!mounted) return;
      scene.current = createLineageScene(container, latestStage.current, onSelect);
    }).catch(() => {
      // The CSS illustration is already visible when WebGL or its chunk is unavailable.
    });
    return () => {
      mounted = false;
      scene.current?.dispose();
      scene.current = null;
    };
  }, [onSelect]);

  useEffect(() => {
    latestStage.current = stage;
    scene.current?.select(stage);
  }, [stage]);

  return (
    <div className="landing-art" data-stage={stage} ref={host} aria-hidden="true">
      <div className="landing-art-fallback"><i /><i /><i /></div>
    </div>
  );
}

export function Landing({ onStart }: LandingProps) {
  const [stage, setStage] = useState(0);
  const [manual, setManual] = useState(false);
  const explorer = useRef<HTMLElement>(null);
  const slides = useRef<HTMLDivElement>(null);
  const scrollTimer = useRef(0);
  const automaticTimer = useRef(0);
  const tookControl = useRef(false);
  const evidence = EVIDENCE[stage];
  const stopAutomatic = useCallback(() => {
    window.clearInterval(automaticTimer.current);
    automaticTimer.current = 0;
  }, []);
  const takeControl = useCallback(() => {
    tookControl.current = true;
    setManual(true);
    stopAutomatic();
  }, [stopAutomatic]);
  const doSelect = useCallback((next: number) => {
    takeControl();
    setStage(next);
  }, [takeControl]);

  useEffect(() => {
    const art = explorer.current?.querySelector(".landing-art");
    if (!art || !window.IntersectionObserver || !window.matchMedia) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    let inView = false;
    const syncAutomatic = () => {
      stopAutomatic();
      if (!inView || tookControl.current || reduced.matches || document.hidden) return;
      automaticTimer.current = window.setInterval(
        () => setStage((current) => (current + 1) % EVIDENCE.length), AUTO_STEP_MS,
      );
    };
    const observer = new IntersectionObserver(([entry]) => {
      inView = entry.intersectionRatio >= .55;
      syncAutomatic();
    }, { threshold: .55 });
    observer.observe(art);
    document.addEventListener("visibilitychange", syncAutomatic);
    reduced.addEventListener("change", syncAutomatic);
    return () => {
      observer.disconnect();
      document.removeEventListener("visibilitychange", syncAutomatic);
      reduced.removeEventListener("change", syncAutomatic);
      stopAutomatic();
    };
  }, [stopAutomatic]);

  useEffect(() => {
    const rail = slides.current;
    if (rail && rail.scrollWidth > rail.clientWidth) {
      rail.scrollTo({ left: stage * rail.clientWidth });
    }
  }, [stage]);

  useEffect(() => () => window.clearTimeout(scrollTimer.current), []);
  const startLink = (
    <a className="landing-primary" href="/app" onClick={(event) => goStart(event, onStart)}>
      Start now <ArrowUpRight size={17} aria-hidden="true" />
    </a>
  );

  return (
    <div className="landing-page">
      <header className="landing-wrap landing-header">
        <a className="landing-brand" href="/" aria-label="ModelVeto home">
          <img src="/brand/modelveto-mark-96.png" alt="" width={32} height={32} />
          <span>ModelVeto</span>
        </a>
        <nav aria-label="Main navigation">
          <a className="landing-nav-workflow" href="#how">How it works</a>
          <a className="landing-nav-app" href="/app" onClick={(event) => goStart(event, onStart)}>
            Open workspace <ArrowUpRight size={15} aria-hidden="true" />
          </a>
        </nav>
      </header>

      <main>
        <div className="landing-wrap landing-hero">
          <div className="landing-intro">
            <p className="landing-category">AI model dependency firewall</p>
            <h1>Trust the lineage, <span>not the label</span></h1>
            <p>See which models your model depends on, then check every known ancestor against your license policy.</p>
            <div className="landing-actions">
              {startLink}
              <a className="landing-secondary" href="#example">Explore the audit <ArrowDown size={15} aria-hidden="true" /></a>
            </div>
          </div>

          <section id="example" className="landing-explorer" aria-labelledby="landing-example-title" tabIndex={-1}
            ref={explorer} onPointerDown={takeControl} onFocusCapture={(event) => {
              if (event.target !== event.currentTarget) takeControl();
            }}>
            <div className="landing-explorer-head">
              <h2 id="landing-example-title"><GitBranch size={16} aria-hidden="true" /> A real model audit</h2>
            </div>
            <div className="landing-figure" data-stage={stage}>
              <LineageArt stage={stage} onSelect={doSelect} />
              <div className="landing-floating-note" aria-hidden="true">
                {EVIDENCE.map(({ label, caption }, index) => (
                  <div key={label} data-active={index === stage}>
                    <span>{label}</span>
                    <p>{caption}</p>
                  </div>
                ))}
              </div>
            </div>
            <div className="landing-explorer-body">
              <div className="landing-slider" data-step={stage}>
                <input aria-label="Trace the ancestry" type="range" min="0" max={EVIDENCE.length - 1} step="1" value={stage}
                  aria-valuetext={evidence.label} onChange={(event) => doSelect(event.currentTarget.valueAsNumber)} />
                <div className="landing-slider-labels" role="group" aria-label="Jump to a layer"
                  aria-describedby="landing-layer-instructions">
                  {EVIDENCE.map(({ label }, index) => (
                    <button type="button" key={label} aria-pressed={stage === index} onClick={() => doSelect(index)}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
              <p id="landing-layer-instructions" className="sr-only">Selecting a layer stops automatic changes.</p>
              <p className="landing-swipe-hint">Swipe to explore each layer</p>
              <div className="landing-evidence-rail" ref={slides}
                onScroll={(event) => {
                  const rail = event.currentTarget;
                  window.clearTimeout(scrollTimer.current);
                  scrollTimer.current = window.setTimeout(() => {
                    if (rail.scrollWidth > rail.clientWidth) {
                      setStage(Math.min(EVIDENCE.length - 1, Math.max(0, Math.round(rail.scrollLeft / rail.clientWidth))));
                    }
                  }, 140);
                }}>
                {EVIDENCE.map((item, index) => (
                  <article key={item.revision} className="landing-evidence" data-active={stage === index}
                    aria-hidden={stage !== index}>
                    <div>
                      <h3>{item.name}</h3>
                      <code>{item.license}</code>
                    </div>
                    <p>{item.description}</p>
                    <a tabIndex={stage === index ? undefined : -1}
                      href={`https://huggingface.co/${item.repo}/blob/${item.revision}/README.md`}>
                      Model card <code>{item.revision.slice(0, 7)}</code><ArrowUpRight size={13} aria-hidden="true" />
                    </a>
                  </article>
                ))}
              </div>
              <span className="sr-only" aria-live={manual ? "polite" : "off"}>{evidence.name}, {evidence.license}</span>
            </div>
          </section>
        </div>

        <div className="landing-light">
          <section id="how" className="landing-wrap landing-workflow" aria-labelledby="landing-workflow-title" tabIndex={-1}>
            <div className="landing-workflow-heading">
              <h2 id="landing-workflow-title">From model dependency<br className="landing-wide-break" /> to verified decision.</h2>
              <p>One workflow across the web workspace, the CLI for CI, and MCP for coding agents.</p>
            </div>
            <ol className="landing-stages">
              {WORKFLOW.map(({ icon: Icon, name, text }, index) => (
                <li key={name}>
                  <div><span>0{index + 1}</span><Icon size={22} strokeWidth={1.6} aria-hidden="true" /></div>
                  <h3>{name}</h3>
                  <p>{text}</p>
                </li>
              ))}
            </ol>
          </section>
          <section className="landing-wrap landing-final" aria-labelledby="landing-final-title">
            <h2 id="landing-final-title">Run an audit yourself.</h2>
            {startLink}
          </section>
          <footer className="landing-wrap landing-footer">
            <span>Built on Relate for the Relate by Neo4j Hackathon 2026</span>
            <span>Policy checks based on available evidence. Not legal advice.</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
