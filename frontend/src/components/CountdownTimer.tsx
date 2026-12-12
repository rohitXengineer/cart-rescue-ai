import { useEffect, useState } from "react";

interface Props {
  endTime: Date;
  onExpire?: () => void;
}

export default function CountdownTimer({ endTime, onExpire }: Props) {
  const [now, setNow] = useState(new Date());

  useEffect(() => {
    const interval = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(interval);
  }, []);

  const diff = Math.max(0, endTime.getTime() - now.getTime());
  const hours = Math.floor(diff / (1000 * 60 * 60));
  const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
  const seconds = Math.floor((diff % (1000 * 60)) / 1000);

  if (diff <= 0) {
    onExpire?.();
    return null;
  }

  return (
    <div className="countdown">
      <div className="countdown-item">
        <span className="countdown-value">{String(hours).padStart(2, "0")}</span>
        <span className="countdown-label">HRS</span>
      </div>
      <span className="countdown-sep">:</span>
      <div className="countdown-item">
        <span className="countdown-value">{String(minutes).padStart(2, "0")}</span>
        <span className="countdown-label">MIN</span>
      </div>
      <span className="countdown-sep">:</span>
      <div className="countdown-item">
        <span className="countdown-value">{String(seconds).padStart(2, "0")}</span>
        <span className="countdown-label">SEC</span>
      </div>
    </div>
  );
}
