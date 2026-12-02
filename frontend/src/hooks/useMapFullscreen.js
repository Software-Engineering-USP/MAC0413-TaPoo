import { useEffect, useRef, useState } from "react";

export default function useMapFullscreen(mapRef) {
  const [isFullscreen, setIsFullscreen] = useState(false);
  const initializedRef = useRef(false);

  useEffect(() => {
    if (!initializedRef.current) {
      initializedRef.current = true;
      return undefined;
    }

    const closeOnEscape = (event) => {
      if (event.key === "Escape" && !event.defaultPrevented) {
        setIsFullscreen(false);
      }
    };
    const resizeMap = window.setTimeout(
      () => mapRef.current?.invalidateSize(),
      0,
    );
    if (isFullscreen) window.addEventListener("keydown", closeOnEscape);

    return () => {
      window.removeEventListener("keydown", closeOnEscape);
      window.clearTimeout(resizeMap);
    };
  }, [isFullscreen, mapRef]);

  return [isFullscreen, setIsFullscreen];
}
