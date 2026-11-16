/** AnySpeed mark: the two engine shapes joined like stars in a constellation. */
export function LogoMark({ size = 36 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden style={{ flex: "none" }}>
      <rect x="1" y="1" width="38" height="38" rx="11" fill="#B9FF66" stroke="#191A23" strokeWidth="1.6" />
      <path d="M12 26 L27 13" stroke="#191A23" strokeWidth="1.6" strokeDasharray="2.2 2.6" strokeLinecap="round" />
      <circle cx="12.5" cy="26" r="5.4" fill="#F0418C" stroke="#191A23" strokeWidth="1.6" />
      <path d="M27 6.8 L33.6 18.4 H20.4 Z" fill="#2FA8C4" stroke="#191A23" strokeWidth="1.6" strokeLinejoin="round" />
    </svg>
  );
}

export function Logo() {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark />
      <span className="text-[1.45rem] font-semibold leading-none tracking-tight">AnySpeed</span>
    </span>
  );
}
