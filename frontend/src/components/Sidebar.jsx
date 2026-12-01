import SavedPlacesCard from "./SavedPlacesCard";

export default function Sidebar({
  children,
  onOpenAbout,
  onOpenAccount,
  accountActionLabel,
  accountActionTitle,
  savedPlaces,
  situacoes,
  onSavePlace,
  onSelectPlace,
  onShowNearbyPlace,
  onRequestRemovePlace,
  onEditPlace,
  savedPlacesState,
  onSearchSlot,
  notificacoes,
}) {
  const bell = notificationButton(notificacoes);

  return (
    <aside
      aria-label="Painel de informações e locais salvos"
      className="app-sidebar w-full md:w-[450px] shrink-0 h-full flex flex-col bg-slate-50 border-r border-slate-200 z-20 shadow-[4px_0_24px_rgba(15,23,42,0.06)] relative"
    >
      <header className="app-header shrink-0 bg-white px-6 pt-5 pb-4 border-b border-slate-200 flex items-center justify-between z-10 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="app-brand-icon w-10 h-10 rounded-xl bg-sky-50 border border-sky-200 flex items-center justify-center text-sky-600 shadow-sm">
            <i className="fa-solid me-0.5 fa-droplet text-lg"></i>
          </div>
          <div>
            <h1 className="app-title font-bold text-slate-900 tracking-tight text-xl leading-tight">
              AquaWatch{" "}
              <span className="text-sky-600 text-[10px] font-bold px-1.5 py-0.5 bg-sky-50 rounded border border-sky-100 align-middle ml-1">
                WEB
              </span>
            </h1>
          </div>
        </div>
        <div className="flex items-center gap-1">
          {onOpenAccount && (
            <button
              type="button"
              onClick={onOpenAccount}
              className="system-account-button h-10 rounded-full px-3 text-xs font-semibold text-sky-800 hover:bg-sky-50 transition"
              title={accountActionTitle}
              aria-label={accountActionTitle}
            >
              <i className="fa-regular fa-user mr-1.5" aria-hidden="true"></i>
              {accountActionLabel}
            </button>
          )}
          {bell && (
            <button
              type="button"
              onClick={notificacoes.alternar}
              aria-pressed={notificacoes.ligadas}
              data-notification-state={bell.state}
              className={`notification-toggle w-10 h-10 rounded-full flex items-center justify-center transition ${bell.className}`}
              title={bell.title}
              aria-label={bell.title}
            >
              <i className={`${bell.icon} text-lg`} aria-hidden="true"></i>
            </button>
          )}
          <button
            type="button"
            onClick={onOpenAbout}
            className="system-info-button w-10 h-10 rounded-full hover:bg-slate-100 flex items-center justify-center text-slate-500 hover:text-slate-700 transition"
            title="Informações do Sistema"
            aria-label="Informações do Sistema"
          >
            <i
              className="fa-regular fa-circle-question text-xl"
              aria-hidden="true"
            ></i>
          </button>
        </div>
      </header>

      <div ref={onSearchSlot} className="sidebar-search-slot" />

      <SavedPlacesCard
        places={savedPlaces}
        situacoes={situacoes}
        onSave={onSavePlace}
        onSelect={onSelectPlace}
        onRemove={onRequestRemovePlace}
        onShowNearby={onShowNearbyPlace}
        onEdit={onEditPlace}
        savedPlacesState={savedPlacesState}
      />
      <div
        id="dashboardSheet"
        className="dashboard-sheet min-h-0 flex-1 overflow-y-auto p-5"
        role="region"
        aria-label="Informações e alertas"
      >
        {children}
      </div>
    </aside>
  );
}

function notificationButton(notificacoes) {
  if (!notificacoes?.suportado) return null;
  if (notificacoes.permissao === "denied") {
    return {
      icon: "fa-solid fa-bell-slash",
      state: "denied",
      className: "text-slate-300 hover:bg-slate-100",
      title:
        "Notificações bloqueadas no navegador. Libere nas configurações do site para receber alertas dos locais salvos.",
    };
  }
  if (notificacoes.ligadas) {
    return {
      icon: "fa-solid fa-bell",
      state: "active",
      className: "bg-sky-50 text-sky-600 hover:bg-sky-100",
      title:
        "Notificações ativas: avisamos quando um local salvo entrar em Alerta ou Emergência. Clique para desativar.",
    };
  }
  return {
    icon: "fa-regular fa-bell",
    state: "inactive",
    className: "text-slate-400 hover:bg-slate-100 hover:text-slate-600",
    title:
      "Ativar notificações quando um local salvo entrar em Alerta ou Emergência",
  };
}
