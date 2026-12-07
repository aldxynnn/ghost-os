import React from 'react';

interface GhostMarkProps {
  className?: string;
  accent?: string;
}

/** Precision optical corner-bracket emblem representing GhostOS targeting reticle. */
export const GhostMark: React.FC<GhostMarkProps> = ({
  className = 'w-5 h-5',
  accent = '#38BDF8',
}) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={className}
    aria-hidden="true"
  >
    <rect
      x="1.5"
      y="1.5"
      width="21"
      height="21"
      rx="5"
      fill="#141821"
      stroke="#252B3B"
      strokeWidth="1.2"
    />
    <path
      d="M6.5 10V6.5H10M14 6.5H17.5V10M17.5 14V17.5H14M10 17.5H6.5V14"
      stroke={accent}
      strokeWidth="1.7"
      strokeLinecap="square"
    />
    <rect x="10.5" y="10.5" width="3" height="3" fill={accent} />
  </svg>
);
