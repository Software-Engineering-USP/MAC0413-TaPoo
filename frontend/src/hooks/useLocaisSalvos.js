import { useCallback, useEffect, useMemo, useState } from "react";
import {
  atualizarLocalConta,
  criarLocalConta,
  listarLocaisConta,
  removerLocalConta,
} from "../api/cliente";
import { loadSavedPlaces } from "../mapData";
import { raioDoLocal } from "../situacaoLocal";

const CHAVE_NAVEGADOR = "aquaWatchSavedPlaces";
const prefixoImportacao = "aquaWatchImportacaoLocais:";

/** Zoom do mapa que mostra o círculo do raio inteiro (a API não guarda zoom). */
export function zoomParaRaio(raioKm) {
  if (raioKm <= 1) return 15;
  if (raioKm <= 2) return 14;
  if (raioKm <= 5) return 13;
  if (raioKm <= 10) return 12;
  if (raioKm <= 20) return 11;
  return 10;
}

/** Local da API no formato que o mapa e os cartões usam. */
export function localDaConta(local) {
  return {
    id: local.id,
    name: local.rotulo,
    center: [local.latitude, local.longitude],
    zoom: zoomParaRaio(local.raio_km),
    raioKm: local.raio_km,
  };
}

function corpoDoLocal(place) {
  return {
    rotulo: place.name,
    latitude: place.center[0],
    longitude: place.center[1],
    raio_km: raioDoLocal(place),
  };
}

/** Mesmo lugar: mesmo nome (sem diferenciar maiúsculas) e centro a ~10 m. */
function mesmoLocal(a, b) {
  const perto = a.center.every(
    (valor, indice) => Math.abs(valor - b.center[indice]) < 1e-4,
  );
  return (
    perto &&
    a.name.trim().toLocaleLowerCase("pt-BR") ===
      b.name.trim().toLocaleLowerCase("pt-BR")
  );
}

function lerDecisaoImportacao(usuarioId) {
  try {
    return localStorage.getItem(prefixoImportacao + usuarioId);
  } catch {
    return null;
  }
}

function gravarDecisaoImportacao(usuarioId, decisao) {
  try {
    localStorage.setItem(prefixoImportacao + usuarioId, decisao);
  } catch {
    // Sem armazenamento, a oferta pode voltar na próxima visita; não perde dados.
  }
}

/** Mensagem curta para um erro da API ou da rede. */
export function mensagemDeErro(error, acao) {
  if (error?.status === 401) {
    return "Sua sessão expirou. Entre de novo para usar os locais da conta.";
  }
  if (error?.status === 422 && /no máximo/.test(error.message)) {
    const texto = error.message;
    return `${texto.charAt(0).toUpperCase()}${texto.slice(1)}. Remova um local para salvar outro.`;
  }
  if (!error?.status) {
    return `Sem conexão com o servidor: não foi possível ${acao}. Tente de novo.`;
  }
  return `Não foi possível ${acao}: ${error.message}`;
}

/**
 * Locais salvos: os da conta, com a sessão ativa; senão, os deste navegador.
 *
 * Sair da conta só volta a mostrar os locais do navegador: os da conta continuam no
 * servidor. No primeiro login de cada conta, os locais do navegador que ainda não
 * estão nela podem ser importados uma vez (ou a oferta é dispensada).
 */
export default function useLocaisSalvos({ token, conta }) {
  const logado = Boolean(token && conta);
  const usuarioId = conta?.id;
  const [locaisNavegador, setLocaisNavegador] = useState(loadSavedPlaces);
  const [locaisConta, setLocaisConta] = useState([]);
  const [estado, setEstado] = useState("pronto");
  const [erro, setErro] = useState("");
  const [importando, setImportando] = useState(false);
  const [decisaoImportacao, setDecisaoImportacao] = useState(null);
  // Conta cuja lista já chegou; antes disso não dá para comparar com o navegador.
  const [carregadaPara, setCarregadaPara] = useState(null);

  useEffect(() => {
    try {
      localStorage.setItem(CHAVE_NAVEGADOR, JSON.stringify(locaisNavegador));
    } catch (error) {
      console.error("Unable to save map locations.", error);
    }
  }, [locaisNavegador]);

  useEffect(() => {
    setErro("");
    if (!logado) {
      setLocaisConta([]);
      setEstado("pronto");
      setCarregadaPara(null);
      return undefined;
    }

    let cancelado = false;
    setEstado("carregando");
    setDecisaoImportacao(lerDecisaoImportacao(usuarioId));
    listarLocaisConta(token)
      .then((locais) => {
        if (cancelado) return;
        setLocaisConta(locais.map(localDaConta));
        setEstado("pronto");
        setCarregadaPara(usuarioId);
      })
      .catch((error) => {
        if (cancelado) return;
        setEstado("erro");
        setErro(mensagemDeErro(error, "carregar os locais da conta"));
      });
    return () => {
      cancelado = true;
    };
  }, [logado, token, usuarioId]);

  // Locais do navegador que a conta ainda não tem, enquanto a oferta estiver aberta.
  const paraImportar = useMemo(() => {
    if (!logado || carregadaPara !== usuarioId || decisaoImportacao) return [];
    return locaisNavegador.filter(
      (local) => !locaisConta.some((daConta) => mesmoLocal(local, daConta)),
    );
  }, [
    logado,
    carregadaPara,
    usuarioId,
    decisaoImportacao,
    locaisNavegador,
    locaisConta,
  ]);

  // A oferta é do primeiro login: sem nada a importar nele, ela não aparece depois,
  // nem quando um local removido da conta ainda está na lista deste navegador.
  useEffect(() => {
    const carregada = logado && carregadaPara === usuarioId;
    if (carregada && !decisaoImportacao && paraImportar.length === 0) {
      gravarDecisaoImportacao(usuarioId, "sem-pendentes");
      setDecisaoImportacao("sem-pendentes");
    }
  }, [
    logado,
    carregadaPara,
    usuarioId,
    decisaoImportacao,
    paraImportar.length,
  ]);

  const executar = useCallback(async (acao, tarefa) => {
    setErro("");
    try {
      await tarefa();
      return true;
    } catch (error) {
      setErro(mensagemDeErro(error, acao));
      return false;
    }
  }, []);

  const adicionar = useCallback(
    (place) => {
      if (!logado) {
        setLocaisNavegador((atuais) => [...atuais, place]);
        return Promise.resolve(true);
      }
      return executar("salvar o local", async () => {
        const criado = await criarLocalConta(token, corpoDoLocal(place));
        setLocaisConta((atuais) => [
          ...atuais,
          { ...localDaConta(criado), zoom: place.zoom },
        ]);
      });
    },
    [logado, token, executar],
  );

  const editar = useCallback(
    (place, { name, raioKm }) => {
      if (!logado) {
        setLocaisNavegador((atuais) =>
          atuais.map((item) =>
            item === place ? { ...item, name, raioKm } : item,
          ),
        );
        return Promise.resolve(true);
      }
      return executar("editar o local", async () => {
        const atualizado = await atualizarLocalConta(token, place.id, {
          rotulo: name,
          raio_km: raioKm,
        });
        setLocaisConta((atuais) =>
          atuais.map((item) =>
            item.id === place.id
              ? { ...localDaConta(atualizado), zoom: item.zoom }
              : item,
          ),
        );
      });
    },
    [logado, token, executar],
  );

  const remover = useCallback(
    (place) => {
      if (!logado) {
        setLocaisNavegador((atuais) => atuais.filter((item) => item !== place));
        return Promise.resolve(true);
      }
      return executar("remover o local", async () => {
        await removerLocalConta(token, place.id);
        setLocaisConta((atuais) =>
          atuais.filter((item) => item.id !== place.id),
        );
      });
    },
    [logado, token, executar],
  );

  const importar = useCallback(async () => {
    if (!logado || paraImportar.length === 0) return 0;
    setImportando(true);
    setErro("");
    let importados = 0;
    try {
      // Um por vez, de propósito: a API lista os locais do mais antigo para o mais
      // novo, então criar em sequência mantém a ordem do navegador; e a importação
      // para no primeiro erro (ex.: limite da conta) sabendo quantos entraram. Em
      // paralelo, a ordem viraria sorteio e os pedidos disputariam o limite.
      for (const local of paraImportar) {
        const criado = await criarLocalConta(token, corpoDoLocal(local)); // NOSONAR
        importados += 1;
        setLocaisConta((atuais) => [
          ...atuais,
          { ...localDaConta(criado), zoom: local.zoom },
        ]);
      }
    } catch (error) {
      // A oferta continua aberta: os que já entraram estão na conta e saem da lista
      // pendente, e "Importar" tenta de novo só os restantes.
      setErro(
        `${mensagemDeErro(error, "importar os locais")} ` +
          `${importados} de ${paraImportar.length} foram importados.`,
      );
      return importados;
    } finally {
      setImportando(false);
    }
    // A decisão só é registrada quando tudo entrou (ou com "Agora não").
    gravarDecisaoImportacao(usuarioId, "importados");
    setDecisaoImportacao("importados");
    return importados;
  }, [logado, paraImportar, token, usuarioId]);

  const dispensarImportacao = useCallback(() => {
    gravarDecisaoImportacao(usuarioId, "dispensada");
    setDecisaoImportacao("dispensada");
  }, [usuarioId]);

  let places = [];
  if (!logado) {
    places = locaisNavegador;
  } else if (carregadaPara === usuarioId) {
    places = locaisConta;
  }

  return {
    // Até carregar a conta atual, nunca reaproveita em tela os locais mantidos
    // no estado da conta anterior (inclusive se a nova consulta falhar).
    places,
    modo: logado ? "conta" : "navegador",
    estado,
    erro,
    limparErro: () => setErro(""),
    adicionar,
    editar,
    remover,
    importacao: {
      pendentes: paraImportar.length,
      importando,
      importar,
      dispensar: dispensarImportacao,
    },
  };
}
