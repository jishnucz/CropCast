/** Brief start screen while the app loads: the mark, the name, a thin progress line. */
import { useEffect, useState } from "react";
import Logo from "./Logo";

export default function SplashScreenAgriFlyer({ onComplete }) {
  const [progress, setProgress] = useState(0);
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    const step = setInterval(() => setProgress((p) => Math.min(100, p + 9)), 60);
    const done = setTimeout(() => { setLeaving(true); setTimeout(() => onComplete?.(), 350); }, 900);
    return () => { clearInterval(step); clearTimeout(done); };
  }, [onComplete]);

  return (
    <div className="splash" style={{ opacity: leaving ? 0 : 1 }} aria-label="Loading CropCast">
      <div className="splash-inner">
        <Logo size={52} tile="#1f2f3d" />
        <div className="splash-name">CropCast</div>
        <div className="splash-track"><i style={{ width: `${progress}%` }} /></div>
      </div>
    </div>
  );
}
