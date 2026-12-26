const POSES = [
  "welcome",
  "thinking",
  "asking",
  "presenting",
  "refusing",
  "thanks",
];

/** All poses are loaded once and stacked; only the current one is visible, so switching is instant. */
export default function Genie({ pose }) {
  return (
    <div className="genie" aria-live="polite">
      {POSES.map((p) => (
        <img
          key={p}
          src={`/art/genie/genie-${p}.webp`}
          alt={p === pose ? `Genie is ${p}` : ""}
          className={p === pose ? "show" : ""}
        />
      ))}
    </div>
  );
}
