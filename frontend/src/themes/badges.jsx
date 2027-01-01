// Markers that ride the tip of the active series. All original artwork.
export const DotBadge = ({ color }) => (
  <svg width="16" height="16" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7" fill={color} opacity=".3" /><circle cx="8" cy="8" r="4" fill={color} stroke="#fff" strokeWidth="1.5" /></svg>
);

export const SpiderBadge = ({ size = 28 }) => (
  <svg width={size} height={size} viewBox="0 0 28 28">
    <circle cx="14" cy="14" r="13" fill="#d81f3a" stroke="#fff" strokeWidth="1.5" />
    <g fill="none" stroke="#fff" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 12 8 9 7 5M16 12l4-3 1-4M12 13.5 7 12.500 4 14M16 13.500l5-1 3 1.500M12 15.500 7.500 18 6 22M16 15.500l4.500 2.500 1.500 4M12.500 17 11 20.500l.5 3.500M15.500 17l1.500 3.500-.5 3.500" />
    </g>
    <circle cx="14" cy="10.800" r="2.300" fill="#fff" /><ellipse cx="14" cy="16" rx="2.700" ry="4" fill="#fff" />
  </svg>
);

export const Bill = ({ w = 30, h = 16 }) => (
  <svg width={w} height={h} viewBox="0 0 30 16">
    <rect x=".5" y=".5" width="29" height="15" rx="2" fill="#2f9e62" stroke="#bff0cf" /><rect x="3" y="3" width="24" height="10" rx="1" fill="none" stroke="#bff0cf" strokeWidth=".7" />
    <circle cx="15" cy="8" r="4" fill="#bff0cf" /><text x="15" y="10.600" fontSize="7.500" fontWeight="700" textAnchor="middle" fill="#14613a">$</text>
  </svg>
);

export const CashBadge = ({ size = 30 }) => (
  <svg width={size} height={size} viewBox="0 0 30 30">
    {[20, 15, 10].map((y) => <g key={y}><path d={`M2 ${y}l13-6 13 6-13 6z`} fill="#2f9e62" stroke="#d6f7df" strokeWidth="1" /></g>)}
    <path d="M10.500 6.200 23.500 12.200v3L10.500 9.200z" fill="#e0b040" /><text x="14.500" y="13" fontSize="7" fontWeight="700" textAnchor="middle" fill="#fff">$</text>
  </svg>
);
