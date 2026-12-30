import { useState, type CSSProperties, type PointerEvent } from "react";
import { MiraOrb } from "./orb";

type Point = [x: number, y: number];

// From the horizon to the front. The ends lie outside the picture, so that the layers can move.
const ridges: Point[][] = [
  [[-120, 190], [60, 138], [180, 176], [330, 84], [420, 132], [540, 62], [650, 126], [760, 98], [900, 160], [1040, 70], [1150, 118], [1290, 36], [1400, 104], [1540, 74], [1720, 150]],
  [[-120, 236], [90, 188], [240, 232], [400, 156], [560, 224], [720, 186], [880, 240], [1060, 162], [1210, 214], [1380, 130], [1540, 194], [1720, 168]],
  [[-120, 268], [150, 254], [380, 294], [620, 262], [860, 306], [1100, 256], [1330, 280], [1520, 222], [1720, 236]],
  [[-120, 306], [250, 326], [560, 362], [900, 372], [1250, 344], [1480, 300], [1720, 286]],
];
const stars: [x: number, y: number, size: number][] = [
  [12, 17, 15], [22, 39, 9], [31, 12, 8], [41, 25, 6], [63, 11, 9], [71, 31, 7], [79, 16, 16], [89, 36, 9], [93, 10, 7],
];

const land = (ridge: Point[]) => "M-120 460L" + ridge.map(point => point.join(" ")).join("L") + "L1720 460Z";

/** Pine trees along a ridge, taller towards the sides. */
function forest(ridge: Point[], size: number, gap: number) {
  let path = "";
  for (let x = -110, i = 0; x < 1700; x += gap + i * 11 % 13, i++) {
    const end = ridge.findIndex(point => point[0] >= x);
    const [[x1, y1], [x2, y2]] = [ridge[end - 1], ridge[end]];
    const height = Math.round(size * (.3 + Math.abs(x - 800) / 1500 + (i * 37 % 23) / 60)), half = Math.round(height / 5);
    const top = Math.round(y1 + (y2 - y1) * (x - x1) / (x2 - x1) - height * .85);
    path += `M${x} ${top}l${half} ${height}h${-2 * half}z`;
  }
  return path;
}
const depth = (value: number) => ({ "--depth": value }) as CSSProperties;

// Created once, so a touch or the end of the screen doesn't draw them again.
const scenery = <>
  <div className="opening-stars" style={depth(6)} aria-hidden>
    {stars.map(([x, y, size]) => <svg key={x} viewBox="0 0 80 80" style={{ left: x + "%", top: y + "%", width: size }}>
      <path d="M40 4C44 29 51 36 76 40C51 44 44 51 40 76C36 51 29 44 4 40C29 36 36 29 40 4Z"/>
    </svg>)}
  </div>
  <svg className="opening-land" viewBox="0 0 1600 420" preserveAspectRatio="xMidYMax slice" aria-hidden>
    {ridges.map((ridge, i) => <g key={i} style={depth([8, 15, 25, 40][i])}>
      <path d={land(ridge) + (i === 2 ? forest(ridge, 44, 17) : i === 3 ? forest(ridge, 92, 24) : "")}/>
    </g>)}
  </svg>
</>;
const mira = <div className="opening-mira">
  <div style={depth(-12)}><MiraOrb/></div>
  <div role="status"><strong>Mira</strong><p>Opening your workspace</p></div>
</div>;

/**
 * Mira rises over the mountains of the Home page while the workspace opens. The layers follow the
 * pointer, and a touch sends out a ring of light.
 */
export function Opening({ waiting }: { waiting: boolean }) {
  const [gone, setGone] = useState(false);
  const [touch, setTouch] = useState({ count: 0, x: 0, y: 0 });
  // Another profile can wait for its workspace again.
  if (waiting && gone) setGone(false);
  if (gone) return null;

  function follow({ clientX, clientY, currentTarget: scene }: PointerEvent<HTMLDivElement>) {
    scene.style.setProperty("--x", (clientX / window.innerWidth * 2 - 1).toFixed(3));
    scene.style.setProperty("--y", (clientY / window.innerHeight * 2 - 1).toFixed(3));
  }

  // The app is already usable while the screen fades out.
  return <div className="opening" data-leaving={!waiting || undefined}
    onAnimationEnd={e => { if (!waiting && e.target === e.currentTarget) setGone(true); }}>
    <div className="opening-scene" onPointerMove={follow} onPointerDown={e => {
      follow(e);
      setTouch({ count: touch.count + 1, x: e.clientX, y: e.clientY });
    }}>
      {scenery}
      {touch.count > 0 && <i className="opening-ring" key={touch.count} style={{ left: touch.x, top: touch.y }} aria-hidden/>}
      {mira}
    </div>
  </div>;
}
