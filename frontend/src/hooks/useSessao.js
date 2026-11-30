import { useCallback, useEffect, useState } from "react";
import {
  cadastrarConta,
  encerrarSessaoConta,
  entrarConta,
  obterConta,
  registrarCallbackSessaoExpirada,
} from "../api/cliente";

const CHAVE_SESSAO = "aquaWatchSession";

function lerTokenSalvo() {
  try {
    return localStorage.getItem(CHAVE_SESSAO);
  } catch {
    return null;
  }
}

function salvarToken(token) {
  try {
    localStorage.setItem(CHAVE_SESSAO, token);
    return true;
  } catch {
    return false;
  }
}

function removerToken() {
  try {
    localStorage.removeItem(CHAVE_SESSAO);
  } catch {
    // O estado React ainda encerra a sessão se o armazenamento estiver indisponível.
  }
}

export default function useSessao() {
  const [token, setToken] = useState(lerTokenSalvo);
  const [conta, setConta] = useState(null);
  const [estado, setEstado] = useState(() =>
    token ? "verificando" : "desconectada",
  );
  const [mensagem, setMensagem] = useState("");
  const [tentativa, setTentativa] = useState(0);

  const expirarSessao = useCallback(
    (tokenExpirado) => {
      if (!token || token !== tokenExpirado) return;
      removerToken();
      setToken(null);
      setConta(null);
      setEstado("desconectada");
      setMensagem("Sua sessão expirou. Entre novamente para acessar a conta.");
    },
    [token],
  );

  useEffect(
    () => registrarCallbackSessaoExpirada(expirarSessao),
    [expirarSessao],
  );

  useEffect(() => {
    if (!token) {
      setConta(null);
      setEstado("desconectada");
      return undefined;
    }

    if (conta) {
      setEstado("ativa");
      return undefined;
    }

    let cancelada = false;
    setEstado("verificando");
    setMensagem("Verificando sua sessão…");
    obterConta(token)
      .then((perfil) => {
        if (cancelada) return;
        setConta(perfil);
        setEstado("ativa");
        setMensagem("Sessão ativa. Seus locais salvos ficam na sua conta.");
      })
      .catch((error_) => {
        if (cancelada) return;
        if (error_.status === 401) {
          expirarSessao(token);
          return;
        }
        setEstado("indisponivel");
        setMensagem(
          error_.message ||
            "Não foi possível confirmar a sessão. Tente novamente mais tarde.",
        );
      });

    return () => {
      cancelada = true;
    };
  }, [token, conta, tentativa, expirarSessao]);

  useEffect(() => {
    if (!token || estado !== "indisponivel") return undefined;

    const tentarAoVoltar = () => setTentativa((atual) => atual + 1);
    window.addEventListener("focus", tentarAoVoltar);
    return () => window.removeEventListener("focus", tentarAoVoltar);
  }, [token, estado]);

  const autenticar = useCallback(async ({ mode, name, email, password }) => {
    const sessao =
      mode === "cadastro"
        ? await cadastrarConta({
            nome: name.trim(),
            email: email.trim(),
            senha: password,
          })
        : await entrarConta({ email: email.trim(), senha: password });

    const tokenPersistido = salvarToken(sessao.token);
    setConta(sessao.usuario);
    setToken(sessao.token);
    setEstado("ativa");
    setMensagem(
      tokenPersistido
        ? "Conta conectada. Seus locais salvos ficam na sua conta."
        : "Conta conectada, mas a sessão não poderá ser restaurada após fechar a página.",
    );
  }, []);

  const sair = useCallback(() => {
    const tokenAtual = token;
    removerToken();
    setToken(null);
    setConta(null);
    setEstado("desconectada");
    setMensagem(
      "Você saiu da conta. Os locais dela continuam salvos nela; aqui ficam os deste navegador.",
    );

    if (tokenAtual) {
      void encerrarSessaoConta(tokenAtual).catch((error_) => {
        console.warn(
          "O servidor não confirmou o encerramento da sessão.",
          error_,
        );
      });
    }
  }, [token]);

  const revalidar = useCallback(() => {
    if (token && !conta) setTentativa((atual) => atual + 1);
  }, [token, conta]);

  return { conta, token, estado, mensagem, autenticar, sair, revalidar };
}
