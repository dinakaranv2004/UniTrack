import { useState } from "react";
import { getPosterUrl } from "../api";

export default function MediaThumb({ item, className = "", textSize = "text-sm" }) {
  const src = getPosterUrl(item);
  const [failedSrc, setFailedSrc] = useState(null);

  if (src && failedSrc !== src) {
    return (
      <img
        src={src}
        alt={item?.title || "cover"}
        loading="lazy"
        onError={() => setFailedSrc(src)}
        className={`h-full w-full object-cover transition-transform duration-500 group-hover:scale-105 ${className}`}
      />
    );
  }

  return (
    <div className={`flex h-full w-full flex-col items-center justify-center bg-gradient-to-br from-slate-800 via-slate-900 to-slate-950 p-3 text-center ${className}`}>
      <span className={`font-extrabold tracking-tight text-sky-300/80 line-clamp-3 ${textSize}`}>
        {item?.title || "Media"}
      </span>
    </div>
  );
}
