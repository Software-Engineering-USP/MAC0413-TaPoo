import { useEffect, useRef } from "react";
import L from "leaflet";

function pickedPlaceIcon() {
  return L.divIcon({
    className: "city-marker saved-place-marker picked-place-marker",
    iconSize: [20, 20],
    iconAnchor: [10, 10],
  });
}

// Modo "apontar no mapa" de um local novo: o próximo clique define o ponto, e Esc
// cancela. Depois, marca o ponto escolhido enquanto a pessoa dá nome ao local.
export default function usePickPlace(
  mapRef,
  { isPickingPlace, pickedPlace, onPickPlace, onCancelPickPlace },
) {
  const handlersRef = useRef({ onPickPlace, onCancelPickPlace });
  handlersRef.current = { onPickPlace, onCancelPickPlace };

  useEffect(() => {
    const map = mapRef.current;
    if (!isPickingPlace || !map) return undefined;

    // Um popup aberto cobriria o ponto que a pessoa quer apontar.
    map.closePopup();

    const handleClick = (event) => {
      map.closePopup();
      handlersRef.current.onPickPlace?.(event.latlng, map.getZoom());
    };
    const handleKeyDown = (event) => {
      if (event.key !== "Escape") return;
      // Esc sai só da escolha: sem isto, chegaria também à tela cheia
      // (useMapFullscreen escuta no window) e fecharia as duas de uma vez.
      event.stopPropagation();
      handlersRef.current.onCancelPickPlace?.();
    };
    map.on("click", handleClick);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      map.off("click", handleClick);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isPickingPlace, mapRef]);

  useEffect(() => {
    const map = mapRef.current;
    if (!pickedPlace || !map) return undefined;
    const marker = L.marker(pickedPlace, {
      icon: pickedPlaceIcon(),
      interactive: false,
    }).addTo(map);
    return () => {
      if (map.hasLayer(marker)) map.removeLayer(marker);
    };
  }, [pickedPlace, mapRef]);
}
