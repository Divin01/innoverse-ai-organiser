export function MiraOrb() {
  return <div className="mira-orb" aria-hidden>
    <div className="orb-halo"/>
    <div className="orb-core">
      <div className="orb-wave"/><div className="orb-wave"/><div className="orb-wave"/>
      <svg viewBox="0 0 80 80" fill="white">
        <path d="M40 4C44 29 51 36 76 40C51 44 44 51 40 76C36 51 29 44 4 40C29 36 36 29 40 4Z"/>
      </svg>
    </div>
    <div className="orb-stars"><i/><i/><i/><i/></div>
  </div>;
}
