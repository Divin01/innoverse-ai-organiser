// Small deterministic variations keep the silhouettes identical during hydration.
function Grove({ from, to, y, slope, size, count, colour }: {
  from: number; to: number; y: number; slope: number; size: number; count: number; colour: string;
}) {
  return <g fill={colour}>{Array.from({ length: count }, (_, i) => {
    const t = i / count;
    const height = size * (.24 + ((i * 37 + 7) % 53) / 70);
    return <use key={i} href="#pine" x={(from + (to - from) * t).toFixed(1)}
      y={(y + t * slope - height).toFixed(1)} width={(height * .45).toFixed(1)} height={height.toFixed(1)} />;
  })}</g>;
}

export default function Landscape() {
  return <div className="sky" aria-hidden>
    <svg viewBox="0 0 1020 346" preserveAspectRatio="none">
      <defs>
        <linearGradient id="dawn" x2="0" y2="1">
          <stop stopColor="#dad7ff" /><stop offset=".32" stopColor="#f4e6ff" />
          <stop offset=".53" stopColor="#ffdfd0"/><stop offset="1" stopColor="#c7bcfa"/>
        </linearGradient>
        <radialGradient id="glow">
          <stop stopColor="#ffdeac"/><stop offset=".5" stopColor="#ffdfc7" stopOpacity=".76"/><stop offset="1" stopColor="#ffe2ed" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="mist"><stop stopColor="#fff"/><stop offset=".25" stopColor="#fdfcff" stopOpacity=".98"/><stop offset=".43" stopColor="#fdfcff" stopOpacity=".68"/><stop offset=".68" stopColor="#fdfcff" stopOpacity="0"/></linearGradient>
        <linearGradient id="ridge" x1=".3" y1=".6" x2=".9" y2=".4">
          <stop stopColor="#aa9fe7"/><stop offset="1" stopColor="#8275ce"/>
        </linearGradient>
        <symbol id="pine" viewBox="0 0 45 100">
          <path d="m22 0 3 13 3 5-2-1 4 8-3-1 6 10-4-1 5 8-4-1 7 11-5-2 6 11-6-2 8 12-6-2 8 11-6-1 9 14-20-6 1 14h-6l1-14-21 7 10-15-7 2 9-13-8 4 9-14-6 1 7-10-6 3 8-13-5 3 6-11-4 3 6-12-4 4 5-12-3 3Z"/>
        </symbol>
      </defs>
      <rect width="1020" height="346" fill="url(#dawn)" />
      <ellipse cx="712" cy="136" rx="260" ry="148" fill="url(#glow)"/>
      <g fill="#fff" opacity=".65">
        <path d="M385 92q47-4 67-18 16-13 39-8 18-16 46-1 20 12 33 8 30-4 62 10-21-2-33 0l-24 4z"/>
        <path d="M760 78q43-9 57-21 23-12 46 0 18-15 39-7 17 6 20 13 22-4 32 6l48 4z"/>
        <path d="M593 111q32-10 61-3l53 3zm160 1 35-5 58 4z"/>
      </g>
      <ellipse className="sun" cx="714" cy="119" rx="34" ry="34" fill="#fffbdd"/>
      <path fill="#dfc8e5" d="m0 140 238-58 175 26 48-4 57 21 36-12 39 9 42-1 37 10 16-4 35 7 39-10 55-3 23-17 15 3 32-10 22 7 32-5 91 38v210H0Z"/>
      <path fill="#cbbcec" d="m0 176 347-66 54 8 73-26 39 16 28-1 37 17 34 4 55 25 14-2 51 15 60 8 228-13v190H0Z"/>
      <path fill="#bcaee8" d="m1020 92-33-13-37 17-29 6-35 12-30-3-43 20-21 3-42 18-35 6-33 14-90 9v180h428z"/>
      <path fill="#ad9edd" d="M0 185 342 95l60 18 27 2 49 19 24-4 52 9 37 16 35 3 36 17 76 13v187H0Z"/>
      <path fill="url(#ridge)" d="M1020 119 948 108 883 138 823 143 754 168 712 183 648 193 540 220V350H1020Z"/>
      <path fill="#9184d0" d="M205 129 402 129 533 161 584 166 652 194 772 228 305 270Z"/>
      <Grove from={812} to={1020} y={154} slope={-27} size={25} count={65} colour="#897ac8" />
      <path fill="#7969b8" d="M1020 111Q917 121 862 156T654 213V345H1020Z" />
      <Grove from={825} to={1020} y={184} slope={-55} size={43} count={42} colour="#7969b8"/>
      <path fill="#6453a2" d="M1020 148Q915 152 856 181T600 254V345H1020Z"/>
      <Grove from={817} to={1020} y={202} slope={-50} size={54} count={45} colour="#6453a2"/>
      <path fill="#514189" d="M774 247Q946 160 1020 157V346H770Z"/>
      <Grove from={897} to={1020} y={193} slope={-26} size={71} count={26} colour="#514189"/>
      <g fill="#493780">
        <use href="#pine" x="913" y="102" width="42" height="108"/><use href="#pine" x="958" y="74" width="54" height="123"/>
        <use href="#pine" x="990" y="103" width="41" height="98"/><use href="#pine" x="863" y="140" width="34" height="88"/>
      </g>
      <g className="birds" fill="none" stroke="#625487" strokeWidth="1.7" strokeLinecap="round">
        <path d="M597 87q6 0 9 4 1-5 8-7M620 73q5-1 8 3 2-4 7-5M633 91q4 0 6 3 1-3 5-4"/>
      </g>
      <rect width="1020" height="346" fill="url(#mist)" />
    </svg>
  </div>;
}
