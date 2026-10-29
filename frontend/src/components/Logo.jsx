/** CropCast mark: three rain bars hanging from a line, the same visual language as the week strip. */
export default function Logo({ size = 28, tile = "#15212c", mark = "#7fb0e6" }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill={tile} />
      <path d="M7 9.5h18" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
      <rect x="9" y="11" width="3.4" height="8" rx="1.2" fill={mark} />
      <rect x="14.3" y="11" width="3.4" height="13" rx="1.2" fill={mark} />
      <rect x="19.6" y="11" width="3.4" height="5" rx="1.2" fill={mark} />
    </svg>
  );
}
