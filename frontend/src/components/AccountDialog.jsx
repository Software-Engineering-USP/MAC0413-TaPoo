import { useCallback, useEffect, useRef, useState } from "react";
import { usaApiReal } from "../api/cliente";
import NotificationSettings from "./NotificationSettings";

const SECOES_DA_CONTA = [
  ["conta", "Conta"],
  ["notificacoes", "Notificações"],
];

function tituloDoDialogo(account, sessionNeedsRecovery) {
  if (account) return "Sua conta";
  if (sessionNeedsRecovery) return "Verificar sessão";
  return "Acesse sua conta";
}

function AccountDetails({
  account,
  token,
  section,
  setSection,
  statusMessage,
  focusRef,
  onClose,
  onSignOut,
}) {
  return (
    <div className="space-y-4">
      <div className="rounded-2xl bg-slate-50 p-4">
        <p className="font-semibold text-slate-800">{account.nome}</p>
        <p className="mt-1 text-sm text-slate-600">{account.email}</p>
      </div>
      <fieldset className="grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-sm">
        <legend className="sr-only">Seções da conta</legend>
        {SECOES_DA_CONTA.map(([value, label]) => {
          const selected = section === value;
          const buttonClass = selected
            ? "rounded-lg bg-white px-3 py-2 font-semibold text-sky-800 shadow-sm"
            : "rounded-lg px-3 py-2 font-semibold text-slate-700 hover:text-slate-900";

          return (
            <button
              key={value}
              type="button"
              onClick={() => setSection(value)}
              className={buttonClass}
              aria-pressed={selected}
            >
              {label}
            </button>
          );
        })}
      </fieldset>
      {statusMessage && (
        <output className="block text-xs leading-relaxed text-slate-700">
          {statusMessage}
        </output>
      )}
      {section === "notificacoes" ? (
        <NotificationSettings token={token} email={account.email} />
      ) : (
        <AccountActions
          focusRef={focusRef}
          onClose={onClose}
          onSignOut={onSignOut}
        />
      )}
    </div>
  );
}

function AccountActions({ focusRef, onClose, onSignOut }) {
  return (
    <div className="flex justify-between gap-3">
      <button
        type="button"
        ref={focusRef}
        onClick={() => void onSignOut()}
        className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
      >
        Sair da conta
      </button>
      <button
        type="button"
        onClick={onClose}
        className="rounded-xl bg-sky-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-sky-800"
      >
        Concluir
      </button>
    </div>
  );
}

function SessionRecovery({
  statusMessage,
  sessionStatus,
  focusRef,
  onSignOut,
  onRetrySession,
}) {
  let retryLabel = "Tentar novamente";
  if (sessionStatus === "verificando") retryLabel = "Verificando…";

  return (
    <div className="space-y-4">
      <output
        className="block text-xs leading-relaxed text-slate-700"
        aria-live="polite"
      >
        {statusMessage || "Verificando sua sessão…"}
      </output>
      <div className="grid grid-cols-2 gap-3">
        <button
          type="button"
          onClick={() => void onSignOut()}
          className="rounded-xl border border-slate-300 px-4 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
        >
          Sair da conta
        </button>
        <button
          ref={focusRef}
          type="button"
          onClick={onRetrySession}
          disabled={sessionStatus === "verificando"}
          className="rounded-xl bg-sky-700 px-4 py-3 text-sm font-bold text-white transition hover:bg-sky-800 disabled:cursor-wait disabled:opacity-60"
        >
          {retryLabel}
        </button>
      </div>
    </div>
  );
}

function AccountAccessForm({
  statusMessage,
  mode,
  setMode,
  name,
  setName,
  email,
  setEmail,
  password,
  setPassword,
  error,
  clearError,
  isBusy,
  submitLabel,
  focusRef,
  onSubmit,
}) {
  const passwordAutoComplete =
    mode === "cadastro" ? "new-password" : "current-password";
  const passwordMinLength = mode === "cadastro" ? 8 : 1;

  return (
    <>
      {statusMessage && (
        <output className="block text-xs leading-relaxed text-slate-700">
          {statusMessage}
        </output>
      )}
      {!usaApiReal && (
        <p className="rounded-xl bg-amber-50 p-3 text-xs leading-relaxed text-amber-900">
          Modo demonstração: conta e sessão são simuladas neste navegador. Use
          uma senha fictícia; a senha não é validada.
        </p>
      )}
      <div className="grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-sm">
        {[
          ["entrar", "Entrar"],
          ["cadastro", "Criar conta"],
        ].map(([value, label]) => {
          const selected = mode === value;
          const buttonClass = selected
            ? "rounded-lg bg-white px-3 py-2 font-semibold text-sky-800 shadow-sm"
            : "rounded-lg px-3 py-2 font-semibold text-slate-700 hover:text-slate-900";

          return (
            <button
              key={value}
              type="button"
              onClick={() => {
                setMode(value);
                setPassword("");
                clearError();
              }}
              className={buttonClass}
              aria-pressed={selected}
            >
              {label}
            </button>
          );
        })}
      </div>

      <form className="space-y-3" onSubmit={onSubmit}>
        {mode === "cadastro" && (
          <label className="block text-xs font-semibold text-slate-700">
            <span className="mb-1.5 block">Nome</span>
            <input
              type="text"
              value={name}
              onChange={(event) => setName(event.target.value)}
              autoComplete="name"
              maxLength={100}
              required
              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
            />
          </label>
        )}
        <label className="block text-xs font-semibold text-slate-700">
          <span className="mb-1.5 block">E-mail</span>
          <input
            ref={focusRef}
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            autoComplete="email"
            maxLength={254}
            required
            className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
          />
        </label>
        <label className="block text-xs font-semibold text-slate-700">
          <span className="mb-1.5 block">Senha</span>
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete={passwordAutoComplete}
            minLength={passwordMinLength}
            maxLength={128}
            required
            className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
          />
          {mode === "cadastro" && (
            <span className="mt-1 block font-normal text-slate-600">
              Use pelo menos 8 caracteres.
            </span>
          )}
        </label>
        {error && (
          <p className="text-xs leading-relaxed text-red-700" role="alert">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={isBusy}
          className="w-full rounded-xl bg-sky-700 px-4 py-3 text-sm font-bold text-white transition hover:bg-sky-800 disabled:cursor-wait disabled:opacity-60"
        >
          {submitLabel}
        </button>
      </form>
    </>
  );
}

function AccountDialogContent({
  account,
  token,
  section,
  setSection,
  sessionNeedsRecovery,
  statusMessage,
  sessionStatus,
  focusRef,
  onClose,
  onSignOut,
  onRetrySession,
  formProps,
}) {
  if (account) {
    return (
      <AccountDetails
        account={account}
        token={token}
        section={section}
        setSection={setSection}
        statusMessage={statusMessage}
        focusRef={focusRef}
        onClose={onClose}
        onSignOut={onSignOut}
      />
    );
  }

  if (sessionNeedsRecovery) {
    return (
      <SessionRecovery
        statusMessage={statusMessage}
        sessionStatus={sessionStatus}
        focusRef={focusRef}
        onSignOut={onSignOut}
        onRetrySession={onRetrySession}
      />
    );
  }

  return <AccountAccessForm {...formProps} />;
}

export default function AccountDialog({
  open,
  account,
  token,
  sessionStatus,
  statusMessage,
  onClose,
  onAuthenticate,
  onSignOut,
  onRetrySession,
}) {
  const focusRef = useRef(null);
  const titleRef = useRef(null);
  const [section, setSection] = useState("conta");
  const [mode, setMode] = useState("entrar");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState("");
  let submitLabel = "Entrar";
  if (isBusy) submitLabel = "Aguarde…";
  else if (mode === "cadastro") submitLabel = "Criar conta";
  const sessionNeedsRecovery = Boolean(token && !account);

  const close = useCallback(() => {
    setPassword("");
    setError("");
    setSection("conta");
    onClose();
  }, [onClose]);

  useEffect(() => {
    if (!open) return undefined;

    const previouslyFocused = document.activeElement;
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        close();
      }
    };
    document.addEventListener("keydown", handleKeyDown);

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      previouslyFocused?.focus?.();
    };
  }, [open, close]);

  useEffect(() => {
    if (!open) return;
    if (focusRef.current?.disabled) titleRef.current?.focus();
    else focusRef.current?.focus();
  }, [open, account, sessionStatus, sessionNeedsRecovery]);

  if (!open) return null;

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    setIsBusy(true);
    try {
      await onAuthenticate({ mode, name, email, password });
      close();
    } catch (error_) {
      setError(error_.message || "Não foi possível acessar sua conta.");
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[2000] flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-sm">
      <dialog
        open
        aria-modal="true"
        aria-labelledby="accountDialogTitle"
        className="relative m-0 max-h-[90dvh] w-full max-w-sm space-y-5 overflow-y-auto rounded-3xl border border-slate-100 bg-white p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2
              ref={titleRef}
              id="accountDialogTitle"
              tabIndex={-1}
              className="text-lg font-bold text-slate-900"
            >
              {tituloDoDialogo(account, sessionNeedsRecovery)}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              Entre ou crie uma conta para acessar os recursos pessoais do
              AquaWatch. Os locais salvos continuam neste navegador por
              enquanto.
            </p>
          </div>
          <button
            type="button"
            onClick={close}
            aria-label="Fechar conta"
            className="text-slate-500 transition hover:text-slate-800"
          >
            <i className="fa-solid fa-xmark text-xl" aria-hidden="true"></i>
          </button>
        </div>

        <AccountDialogContent
          account={account}
          token={token}
          section={section}
          setSection={setSection}
          sessionNeedsRecovery={sessionNeedsRecovery}
          statusMessage={statusMessage}
          sessionStatus={sessionStatus}
          focusRef={focusRef}
          onClose={close}
          onSignOut={onSignOut}
          onRetrySession={onRetrySession}
          formProps={{
            statusMessage,
            mode,
            setMode,
            name,
            setName,
            email,
            setEmail,
            password,
            setPassword,
            error,
            clearError: () => setError(""),
            isBusy,
            submitLabel,
            focusRef,
            onSubmit: submit,
          }}
        />
      </dialog>
    </div>
  );
}
