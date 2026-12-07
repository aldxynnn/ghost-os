import React from 'react';

interface GhostMarkProps {
  className?: string;
  accent?: string;
  dotAccent?: string;
}

/** Precision optical corner-bracket emblem synced to active theme CSS variables. */
export const GhostMark: React.FC<GhostMarkProps> = ({
  className = 'w-5 h-5',
  accent = 'rgb(var(--g-accent))',
  dotAccent = 'rgb(var(--g-accent-secondary))',
}) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={className}
    aria-hidden="true"
  >
    <rect
      x="1.25"
      y="1.25"
      width="21.5"
      height="21.5"
      rx="5.25"
      fill="rgb(var(--g-900))"
      stroke="rgb(var(--g-700))"
      strokeWidth="1.2"
    />
    <path
      d="M6.25 9.75V6.25H9.75M14.25 6.25H17.75V9.75M17.75 14.25V17.75H14.25M9.75 17.75H6.25V14.25"
      stroke={accent}
      strokeWidth="1.75"
      strokeLinecap="square"
    />
    <path
      d="M12 7.75V9.25M12 14.75V16.25M7.75 12H9.25M14.75 12H16.25"
      stroke={accent}
      strokeWidth="1"
      strokeOpacity="0.5"
    />
    <rect x="10.5" y="10.5" width="3" height="3" rx="0.5" fill={dotAccent} />
  </svg>
);
