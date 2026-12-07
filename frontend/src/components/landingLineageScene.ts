import {
  AmbientLight, BoxGeometry, BufferGeometry, Color, CylinderGeometry, DirectionalLight,
  ExtrudeGeometry, Group, Line, LineBasicMaterial, Mesh, MeshBasicMaterial, MeshStandardMaterial,
  NeutralToneMapping, OrthographicCamera, Raycaster, Scene, Shape, SphereGeometry, Vector2, Vector3, WebGLRenderer,
} from "three";

export interface LineageScene {
  select: (stage: number) => void;
  dispose: () => void;
}

const HEIGHTS = [1.34, 0, -1.34];
const CORAL = new Color("#ff8b77");
const GRAPHITE = new Color("#57504a");
const COPPER = new Color("#e3a16d");

const IDLE_BOARD = new Color("#2d2927");
const ACTIVE_BOARD = new Color("#78523d");
const FOUNDATION_BOARD = new Color("#7c4540");
const PULSE_MS = 1150;
const INTRO_TURN_MS = 4050;

interface Spring {
  value: number;
  velocity: number;
}

function advance(spring: Spring, target: number, seconds: number) {
  const stiffness = 15;
  const distance = spring.value - target;
  const slope = spring.velocity + stiffness * distance;
  const decay = Math.exp(-stiffness * seconds);
  spring.value = target + (distance + slope * seconds) * decay;
  spring.velocity = (spring.velocity - stiffness * slope * seconds) * decay;
  if (Math.abs(spring.value - target) < .001 && Math.abs(spring.velocity) < .015) {
    spring.value = target;
    spring.velocity = 0;
    return false;
  }
  return true;
}

function beveledRectangle(width: number, depth: number, height: number, radius: number) {
  const x = width / 2;
  const y = depth / 2;
  const shape = new Shape();
  shape.moveTo(-x + radius, -y);
  shape.lineTo(x - radius, -y);
  shape.quadraticCurveTo(x, -y, x, -y + radius);
  shape.lineTo(x, y - radius);
  shape.quadraticCurveTo(x, y, x - radius, y);
  shape.lineTo(-x + radius, y);
  shape.quadraticCurveTo(-x, y, -x, y - radius);
  shape.lineTo(-x, -y + radius);
  shape.quadraticCurveTo(-x, -y, -x + radius, -y);
  return new ExtrudeGeometry(shape, {
    depth: height, bevelEnabled: true, bevelThickness: .022, bevelSize: .026,
    bevelSegments: 2, curveSegments: 6,
  }).rotateX(-Math.PI / 2);
}

function trace(points: [number, number][], material: LineBasicMaterial) {
  return new Line(
    new BufferGeometry().setFromPoints(points.map(([x, z]) => new Vector3(x, .14, z))),
    material,
  );
}

function makeBoard(index: number) {
  const group = new Group();
  const top = new MeshStandardMaterial({ color: "#2d2927", roughness: .42, metalness: .22 });
  const core = new MeshStandardMaterial({ color: "#4d4037", roughness: .24, metalness: .26 });
  const edge = new MeshStandardMaterial({ color: "#80736b", roughness: .28, metalness: .32 });
  const signal = new LineBasicMaterial({ color: COPPER, transparent: true, opacity: .76 });
  const circuit = new LineBasicMaterial({ color: "#bb9e86", transparent: true, opacity: .36 });
  const chip = new Mesh(beveledRectangle(1.38, 1.08, .16, .095), core);
  chip.position.y = .14;

  const shell = new Mesh(beveledRectangle(4.18, 2.83, .21, .23), top);
  shell.position.y = -.14;
  const rim = new Mesh(beveledRectangle(4.21, 2.86, .047, .23), edge);
  rim.position.y = -.095;
  group.add(shell, rim, chip);

  for (const side of [-1, 1]) {
    for (let pin = 0; pin < 9; pin++) {
      const z = (pin - 4) * .116;
      const route = trace(
        [[side * .62, z], [side * .92, z], [side * 1.31, z * 1.75], [side * 1.84, z * 1.75]],
        pin % 3 === 0 ? signal : circuit,
      );
      group.add(route);
    }
    for (const x of [-1.79, 1.79]) {
      const eyelet = new Mesh(new CylinderGeometry(.084, .084, .039, 16), edge);
      eyelet.position.set(x, .116, side * 1.13);
      group.add(eyelet);
    }
    group.add(trace([[-1.68, side * .99], [-1.03, side * .99], [-.78, side * .8],
      [.78, side * .8], [1.03, side * .99], [1.68, side * .99]], signal));
  }

  for (let mark = 0; mark < index + 1; mark++) {
    const layerMark = new Mesh(new BoxGeometry(.075, .018, .33), edge);
    layerMark.position.set((mark - index / 2) * .15, .328, 0);
    group.add(layerMark);
  }

  const pulses = [1, .5, .22].map((opacity, index) => {
    const pulse = new Mesh(new SphereGeometry(.045 - index * .009, 8, 6),
      new MeshBasicMaterial({ color: "#fff0dc", transparent: true, opacity }));
    pulse.visible = false;
    group.add(pulse);
    return pulse;
  });
  const pulsePath = [[-.62, -.116], [-.92, -.116], [-1.31, -.203], [-1.84, -.203]].map(
    ([x, z]) => new Vector3(x, .16, z),
  );
  return { group, shell, top, core, edge, signal, pulses, pulsePath };
}

export function createLineageScene(
  host: HTMLDivElement, initialStage: number, onSelect: (stage: number) => void,
): LineageScene | null {
  let renderer: WebGLRenderer;
  try {
    renderer = new WebGLRenderer({ alpha: true, antialias: true, powerPreference: "low-power" });
  } catch {
    return null;
  }

  const scene = new Scene();
  const camera = new OrthographicCamera(-4, 4, 3, -3, .1, 40);
  camera.position.set(6, 4.25, 9);
  camera.lookAt(0, .14, 0);
  scene.add(new AmbientLight("#dcccbc", .82));

  const key = new DirectionalLight("#fff5e9", 2.2);
  key.position.set(2, 5, 6);
  const rim = new DirectionalLight("#df9b6e", 2.7);
  rim.position.set(-5, 4, -3);
  scene.add(key, rim);

  const stack = new Group();
  scene.add(stack);
  const boards = HEIGHTS.map((height, index) => {
    const board = makeBoard(index);
    board.group.position.y = height;
    stack.add(board.group);
    return board;
  });

  const railMaterial = new LineBasicMaterial({ color: "#a99686", transparent: true, opacity: .48 });
  for (const x of [-1.79, 1.79]) {
    for (const z of [-1.13, 1.13]) {
      const geometry = new BufferGeometry().setFromPoints([
        new Vector3(x, HEIGHTS[0], z), new Vector3(x, HEIGHTS[2], z),
      ]);
      stack.add(new Line(geometry, railMaterial));
    }
  }

  renderer.toneMapping = NeutralToneMapping;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
  const canvas = renderer.domElement;
  canvas.addEventListener("webglcontextlost", showFallback);
  canvas.addEventListener("pointerup", pickBoard);
  host.append(canvas);
  host.dataset.rendered = "true";

  let animation = 0;
  let stage = initialStage;
  let inView = false;
  let previousFrame = 0;
  let pulseStart = performance.now();
  let introAt: number | undefined;
  const viewStage = { value: stage, velocity: 0 };
  const highlights = HEIGHTS.map((_, index) => ({ value: Number(index === stage), velocity: 0 }));
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const raycaster = new Raycaster();
  const pointer = new Vector2();
  const pickTargets = boards.map(({ shell }) => shell);

  function showFallback() {
    cancelAnimationFrame(animation);
    animation = 0;
    delete host.dataset.rendered;
  }

  function pickBoard(event: PointerEvent) {
    if (event.button !== 0) return;
    const bounds = canvas.getBoundingClientRect();
    pointer.set(2 * (event.clientX - bounds.left) / bounds.width - 1,
      1 - 2 * (event.clientY - bounds.top) / bounds.height);
    raycaster.setFromCamera(pointer, camera);
    const hit = raycaster.intersectObjects(pickTargets, false)[0];
    if (hit) onSelect(boards.findIndex(({ shell }) => shell === hit.object));
  }

  function draw(now: number) {
    const intro = introAt === undefined || reduced.matches
      ? 1 : Math.max(0, Math.min(1, (now - introAt) / INTRO_TURN_MS));
    stack.rotation.y = -.14 + viewStage.value * .14 + .115 * Math.sin(Math.PI * intro) * Math.sin(2 * Math.PI * intro);
    const pulseProgress = reduced.matches ? 1 : (now - pulseStart) / PULSE_MS;
    boards.forEach(({ group, top, core, edge, signal, pulses, pulsePath }, index) => {
      const weight = Math.max(0, Math.min(1, highlights[index].value));
      const highlight = index === 2 ? CORAL : COPPER;
      group.position.y = HEIGHTS[index] + .16 * weight;
      top.color.lerpColors(IDLE_BOARD, index === 2 ? FOUNDATION_BOARD : ACTIVE_BOARD, weight);
      core.color.lerpColors(GRAPHITE, highlight, weight);
      core.emissive.copy(highlight);
      core.emissiveIntensity = .16 * weight;
      edge.color.lerpColors(GRAPHITE, highlight, weight);
      signal.color.lerpColors(COPPER, highlight, weight);
      signal.opacity = .31 + weight * .64;

      pulses.forEach((pulse, tail) => {
        const progress = (pulseProgress - tail * .05) * 3.65;
        pulse.visible = index === stage && progress > 0 && progress < pulsePath.length - 1;
        if (pulse.visible) {
          const segment = Math.floor(progress);
          pulse.position.lerpVectors(pulsePath[segment], pulsePath[segment + 1], progress - segment);
          pulse.material.opacity = Math.sin(Math.PI * progress / (pulsePath.length - 1)) * (1 - tail * .32);
        }
      });
    });
    renderer.render(scene, camera);
  }

  function queueFrame() {
    if (!animation && host.dataset.rendered && inView && !document.hidden) {
      animation = requestAnimationFrame(frame);
    }
  }

  function frame(now: number) {
    animation = 0;
    const seconds = previousFrame ? (now - previousFrame) / 1000 : 1 / 60;
    previousFrame = now;
    let moving = advance(viewStage, stage, seconds);
    highlights.forEach((spring, index) => {
      moving = advance(spring, Number(index === stage), seconds) || moving;
    });
    draw(now);
    const turning = introAt !== undefined && now - introAt < INTRO_TURN_MS;
    if (!reduced.matches && (moving || turning || now - pulseStart < PULSE_MS)) queueFrame();
    if (!animation) previousFrame = 0;
  }

  function settle() {
    viewStage.value = stage;
    viewStage.velocity = 0;
    highlights.forEach((spring, index) => {
      spring.value = Number(index === stage);
      spring.velocity = 0;
    });
  }

  function syncMotion() {
    if (!host.dataset.rendered) return;
    if (!inView || document.hidden || reduced.matches) {
      cancelAnimationFrame(animation);
      animation = 0;
      previousFrame = 0;
      settle();
      draw(performance.now());
      return;
    }
    introAt ??= performance.now();
    queueFrame();
  }

  function resize() {
    const { clientWidth: width, clientHeight: height } = host;
    if (!width || !height) return;
    const aspect = width / height;
    const view = Math.max(2.62, 2.85 / aspect);
    camera.left = -view * aspect;
    camera.right = view * aspect;
    camera.top = view;
    camera.bottom = -view;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    renderer.render(scene, camera);
  }

  function select(next: number, animate = true) {
    if (animate && next === stage) return;
    stage = next;
    pulseStart = performance.now();
    if (!animate || reduced.matches || !inView || document.hidden) {
      settle();
      draw(pulseStart);
      return;
    }
    queueFrame();
  }

  const sizes = new ResizeObserver(resize);
  sizes.observe(host);
  const viewport = new IntersectionObserver(([entry]) => {
    inView = entry.isIntersecting;
    syncMotion();
  });
  viewport.observe(host);
  document.addEventListener("visibilitychange", syncMotion);
  reduced.addEventListener("change", syncMotion);
  select(stage, false);
  resize();

  return {
    select,
    dispose() {
      cancelAnimationFrame(animation);
      sizes.disconnect();
      viewport.disconnect();
      document.removeEventListener("visibilitychange", syncMotion);
      reduced.removeEventListener("change", syncMotion);
      const materials = new Set<MeshStandardMaterial | MeshBasicMaterial | LineBasicMaterial>();
      scene.traverse((item) => {
        if (item instanceof Mesh || item instanceof Line) {
          item.geometry.dispose();
          materials.add(item.material);
        }
      });
      materials.forEach((material) => material.dispose());
      renderer.dispose();
      canvas.removeEventListener("webglcontextlost", showFallback);
      canvas.removeEventListener("pointerup", pickBoard);
      canvas.remove();
      showFallback();
    },
  };
}
