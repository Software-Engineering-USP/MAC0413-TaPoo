import { useCallback, useEffect, useRef, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router";
import AccountDialog from "./components/AccountDialog";
import {
  AboutDialog,
  ConfirmDialog,
  SavePlaceDialog,
} from "./components/AppDialogs";
import MapView from "./components/MapView";
import MobileNavigation from "./components/MobileNavigation";
import Sidebar from "./components/Sidebar";
import useNotificacoes from "./hooks/useNotificacoes";
import useSituacaoLocais from "./hooks/useSituacaoLocais";
import useSessao from "./hooks/useSessao";
import { loadSavedPlaces } from "./mapData";

function labelAcaoConta(account, sessionStatus) {
  if (account) return account.nome.split(" ")[0];
  if (sessionStatus === "verificando") return "Verificando…";
  if (sessionStatus === "indisponivel") return "Reconectar";
  return "Entrar";
}

function tituloAcaoConta(account, authToken) {
  if (account) return `Conta de ${account.nome}`;
  if (authToken) return "Tentar confirmar sua sessão";
  return "Entrar ou criar conta";
}

export default function App() {
  const appShellRef = useRef(null);
  const mapRef = useRef(null);
  const mapViewRef = useRef(null);
  const searchInputRef = useRef(null);
  const routeChangeFromScrollRef = useRef(false);
  const programmaticScrollTargetRef = useRef(null);
  const programmaticScrollTimeoutRef = useRef(null);

  const [isAboutDialogOpen, setAboutDialogOpen] = useState(false);
  const [isAccountDialogOpen, setAccountDialogOpen] = useState(false);
  const {
    conta: account,
    token: authToken,
    estado: sessionStatus,
    mensagem: accountStatus,
    autenticar: autenticarConta,
    sair: sairDaSessao,
    revalidar: revalidarSessao,
  } = useSessao();
  const [isSaveDialogOpen, setSaveDialogOpen] = useState(false);
  const [placeName, setPlaceName] = useState("Novo local");
  const [placeToRemove, setPlaceToRemove] = useState(null);
  const [savedPlaces, setSavedPlaces] = useState(loadSavedPlaces);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedStation, setSelectedStation] = useState(null);
  // UF do mapa: as estações exibidas e os alertas da barra lateral seguem a mesma.
  const [selectedUf, setSelectedUf] = useState("SP");
  // Pedido de "estações próximas" de um local salvo; a chave repete o mesmo local.
  const [nearbyRequest, setNearbyRequest] = useState(null);
  const [searchSlot, setSearchSlot] = useState(null);
  const situacoes = useSituacaoLocais(savedPlaces);
  const notificacoes = useNotificacoes(savedPlaces, situacoes);
  const location = useLocation();
  const navigate = useNavigate();
  const isInfoSheetOpen = location.pathname === "/informacoes";
  const isLocationsOpen = location.pathname === "/locais";
  const isStationOpen = location.pathname.startsWith("/estacoes/");
  const isSheetOpen = isInfoSheetOpen || isLocationsOpen || isStationOpen;
  const accountActionLabel = labelAcaoConta(account, sessionStatus);
  const accountActionTitle = tituloAcaoConta(account, authToken);

  useEffect(() => {
    try {
      localStorage.setItem("aquaWatchSavedPlaces", JSON.stringify(savedPlaces));
    } catch (error) {
      console.error("Unable to save map locations.", error);
    }
  }, [savedPlaces]);

  const clearProgrammaticScrollTarget = useCallback(() => {
    programmaticScrollTargetRef.current = null;
    if (programmaticScrollTimeoutRef.current !== null) {
      window.clearTimeout(programmaticScrollTimeoutRef.current);
      programmaticScrollTimeoutRef.current = null;
    }
  }, []);

  const scrollToInfoSheet = useCallback(
    (shouldOpen) => {
      const appShell = appShellRef.current;
      const mapView = mapViewRef.current;
      if (
        !appShell ||
        !mapView ||
        !window.matchMedia("(max-width: 767px)").matches
      ) {
        return;
      }

      const requestedTarget = shouldOpen
        ? mapView.offsetHeight - Math.min(180, appShell.clientHeight * 0.35)
        : 0;
      const maxScrollTop = Math.max(
        0,
        appShell.scrollHeight - appShell.clientHeight,
      );
      const scrollTarget = Math.min(Math.max(0, requestedTarget), maxScrollTop);

      if (Math.abs(appShell.scrollTop - scrollTarget) < 2) {
        clearProgrammaticScrollTarget();
        return;
      }

      clearProgrammaticScrollTarget();
      programmaticScrollTargetRef.current = scrollTarget;
      programmaticScrollTimeoutRef.current = window.setTimeout(
        clearProgrammaticScrollTarget,
        1500,
      );
      appShell.scrollTo({ top: scrollTarget, behavior: "smooth" });
    },
    [clearProgrammaticScrollTarget],
  );

  const handleShellScroll = () => {
    const appShell = appShellRef.current;
    if (!appShell || !window.matchMedia("(max-width: 767px)").matches) return;

    if (routeChangeFromScrollRef.current) return;

    const scrollTarget = programmaticScrollTargetRef.current;
    if (scrollTarget !== null) {
      if (Math.abs(appShell.scrollTop - scrollTarget) < 2) {
        clearProgrammaticScrollTarget();
      }
      return;
    }

    if (appShell.scrollTop > 0 && !isSheetOpen) {
      routeChangeFromScrollRef.current = true;
      navigate("/informacoes");
    } else if (appShell.scrollTop <= 1 && isSheetOpen) {
      routeChangeFromScrollRef.current = true;
      navigate("/");
    }
  };

  useEffect(() => {
    if (routeChangeFromScrollRef.current) {
      routeChangeFromScrollRef.current = false;
      return;
    }

    scrollToInfoSheet(isSheetOpen);
  }, [location.pathname, isSheetOpen, scrollToInfoSheet]);

  useEffect(() => {
    const appShell = appShellRef.current;
    if (!appShell) return undefined;

    appShell.addEventListener("scrollend", clearProgrammaticScrollTarget);
    appShell.addEventListener("touchstart", clearProgrammaticScrollTarget, {
      passive: true,
    });
    appShell.addEventListener("wheel", clearProgrammaticScrollTarget, {
      passive: true,
    });

    return () => {
      appShell.removeEventListener("scrollend", clearProgrammaticScrollTarget);
      appShell.removeEventListener("touchstart", clearProgrammaticScrollTarget);
      appShell.removeEventListener("wheel", clearProgrammaticScrollTarget);
      clearProgrammaticScrollTarget();
    };
  }, [clearProgrammaticScrollTarget]);

  useEffect(() => {
    const handleResize = () => scrollToInfoSheet(isSheetOpen);
    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, [isSheetOpen, scrollToInfoSheet]);

  const closeInfoSheet = () => {
    routeChangeFromScrollRef.current = true;
    clearProgrammaticScrollTarget();
    if (appShellRef.current) appShellRef.current.scrollTop = 0;
    navigate("/", { replace: true });
  };

  const saveCurrentPlace = () => {
    setPlaceName("Novo local");
    setSaveDialogOpen(true);
  };

  const confirmSavePlace = (event) => {
    event.preventDefault();
    const name = placeName.trim();
    const map = mapRef.current;
    if (!name || !map) return;

    const center = map.getCenter();
    setSavedPlaces((places) => [
      ...places,
      {
        name: name.slice(0, 40),
        center: [center.lat, center.lng],
        zoom: map.getZoom(),
      },
    ]);
    setSaveDialogOpen(false);
  };

  const confirmRemovePlace = () => {
    if (placeToRemove === null) return;
    setSavedPlaces((places) =>
      places.filter((_, index) => index !== placeToRemove),
    );
    setPlaceToRemove(null);
  };

  const searchSavedPlaces = (event) => {
    event.preventDefault();
    const input = searchInputRef.current;
    const query = searchQuery.trim().toLocaleLowerCase("pt-BR");
    if (!input || !query) return;

    const place = savedPlaces.find((item) =>
      item.name.toLocaleLowerCase("pt-BR").includes(query),
    );

    if (!place) {
      input.setCustomValidity("Local salvo não encontrado.");
      input.reportValidity();
      return;
    }

    input.setCustomValidity("");
    mapRef.current?.flyTo(place.center, place.zoom);
    input.blur();
  };

  const updateSearchQuery = (value) => {
    searchInputRef.current?.setCustomValidity("");
    setSearchQuery(value);
  };

  const selectSavedPlace = (place) => {
    mapRef.current?.flyTo(place.center, place.zoom);
    if (window.matchMedia("(max-width: 767px)").matches) navigate("/");
  };

  const abrirDialogoConta = useCallback(() => {
    searchInputRef.current?.blur();
    setAccountDialogOpen(true);
  }, []);
  const fecharDialogoConta = useCallback(() => setAccountDialogOpen(false), []);
  const sairDaConta = useCallback(() => {
    setAccountDialogOpen(false);
    sairDaSessao();
  }, [sairDaSessao]);

  const showNearbyStations = (place) => {
    setNearbyRequest({
      center: place.center,
      label: place.name,
      key: Date.now(),
    });
    if (window.matchMedia("(max-width: 767px)").matches) navigate("/");
  };

  return (
    <div className="app-shell" ref={appShellRef} onScroll={handleShellScroll}>
      <Sidebar
        onOpenAbout={() => setAboutDialogOpen(true)}
        onOpenAccount={abrirDialogoConta}
        account={account}
        accountActionLabel={accountActionLabel}
        accountActionTitle={accountActionTitle}
        savedPlaces={savedPlaces}
        situacoes={situacoes}
        onSavePlace={saveCurrentPlace}
        onSelectPlace={(place) =>
          mapRef.current?.flyTo(place.center, place.zoom)
        }
        onRequestRemovePlace={setPlaceToRemove}
        onShowNearbyPlace={showNearbyStations}
        onSearchSlot={setSearchSlot}
        notificacoes={notificacoes}
      >
        <Outlet
          context={{
            onCloseInfoSheet: closeInfoSheet,
            onOpenStation: (codigo) => navigate(`/estacoes/${codigo}`),
            savedPlaces,
            situacoes,
            onSavePlace: saveCurrentPlace,
            onSelectSavedPlace: selectSavedPlace,
            onRequestRemovePlace: setPlaceToRemove,
            selectedStation,
            selectedUf,
            onShowNearbyPlace: showNearbyStations,
          }}
        />
      </Sidebar>
      <MapView
        mapRef={mapRef}
        mapViewRef={mapViewRef}
        savedPlaces={savedPlaces}
        situacoes={situacoes}
        searchInputRef={searchInputRef}
        searchQuery={searchQuery}
        onSearchChange={updateSearchQuery}
        onSearch={searchSavedPlaces}
        onSelectStation={setSelectedStation}
        onOpenStation={(codigo) => navigate(`/estacoes/${codigo}`)}
        searchSlot={searchSlot}
        selectedUf={selectedUf}
        onUfChange={setSelectedUf}
        nearbyRequest={nearbyRequest}
      />
      <MobileNavigation
        isInfoSheetOpen={isInfoSheetOpen}
        isLocationsOpen={isLocationsOpen}
        onCloseSheet={closeInfoSheet}
        account={account}
        accountActionLabel={accountActionLabel}
        accountActionTitle={accountActionTitle}
        onOpenAccount={abrirDialogoConta}
      />
      <SavePlaceDialog
        open={isSaveDialogOpen}
        name={placeName}
        onNameChange={setPlaceName}
        onSubmit={confirmSavePlace}
        onClose={() => setSaveDialogOpen(false)}
      />
      <ConfirmDialog
        open={placeToRemove !== null}
        message={
          placeToRemove === null
            ? "Tem certeza?"
            : `Remover "${savedPlaces[placeToRemove]?.name ?? ""}" dos locais salvos?`
        }
        onConfirm={confirmRemovePlace}
        onClose={() => setPlaceToRemove(null)}
      />
      <AccountDialog
        open={isAccountDialogOpen}
        account={account}
        token={authToken}
        sessionStatus={sessionStatus}
        statusMessage={accountStatus}
        onClose={fecharDialogoConta}
        onAuthenticate={autenticarConta}
        onSignOut={sairDaConta}
        onRetrySession={revalidarSessao}
      />
      <AboutDialog
        open={isAboutDialogOpen}
        onClose={() => setAboutDialogOpen(false)}
      />
    </div>
  );
}
