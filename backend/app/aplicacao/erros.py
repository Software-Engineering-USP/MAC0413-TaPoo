from uuid import UUID

from app.dominio.enums import ProvedorLeituras


class ErroAplicacao(Exception):
    """Base dos erros que a camada de API traduz em respostas HTTP."""


class RecursoNaoEncontrado(ErroAplicacao):
    """Base dos erros traduzidos em 404."""


class EstacaoNaoEncontrada(RecursoNaoEncontrado):
    def __init__(self, codigo: int) -> None:
        super().__init__(f"estação {codigo} não encontrada")
        self.codigo = codigo


class MunicipioNaoEncontrado(RecursoNaoEncontrado):
    def __init__(self, uf: str, municipio: str) -> None:
        super().__init__(f"nenhuma estação encontrada em {municipio}/{uf.upper()}")
        self.uf = uf
        self.municipio = municipio


class UsuarioNaoEncontrado(RecursoNaoEncontrado):
    def __init__(self, usuario_id: UUID) -> None:
        super().__init__(f"usuário {usuario_id} não encontrado")
        self.usuario_id = usuario_id


class LocalSalvoNaoEncontrado(RecursoNaoEncontrado):
    """Também para o local de outra conta: a resposta não revela que ele existe."""

    def __init__(self, local_id: UUID) -> None:
        super().__init__(f"local salvo {local_id} não encontrado")
        self.local_id = local_id


class LimiteDeLocaisAtingido(ErroAplicacao):
    """Traduzido em 422: a conta já tem o máximo de locais salvos."""

    def __init__(self, limite: int) -> None:
        super().__init__(f"cada conta pode ter no máximo {limite} locais salvos")
        self.limite = limite


class Conflito(ErroAplicacao):
    """Base dos erros traduzidos em 409: o pedido colide com dados que já existem."""


class EmailJaCadastrado(Conflito):
    def __init__(self, email: str) -> None:
        super().__init__(f"já existe uma conta com o email {email}")
        self.email = email


class LeiturasNaoIntegradas(Conflito):
    """A estação existe, mas nenhuma fonte configurada busca as leituras do provedor dela.

    Traduzido em 409. É diferente de "sem leitura recente": aqui não há nem a quem
    perguntar (#242).
    """

    def __init__(self, codigo: int, provedor: ProvedorLeituras) -> None:
        super().__init__(
            f"as leituras da estação {codigo} vêm do {provedor.value}, que ainda não está integrado"
        )
        self.codigo = codigo
        self.provedor = provedor


class NaoAutenticado(ErroAplicacao):
    """Base dos erros traduzidos em 401: falta uma sessão válida."""

    def __init__(self, mensagem: str = "é preciso entrar na conta") -> None:
        super().__init__(mensagem)


class CredenciaisInvalidas(NaoAutenticado):
    """Email ou senha errados. A mensagem não diz qual dos dois, nem se a conta existe."""

    def __init__(self) -> None:
        super().__init__("email ou senha incorretos")


class SessaoInvalida(NaoAutenticado):
    def __init__(self) -> None:
        super().__init__("sessão inválida ou expirada; entre de novo")


class ContaSuspensa(ErroAplicacao):
    """Traduzido em 403: a conta existe, mas não pode ser usada."""

    def __init__(self) -> None:
        super().__init__("esta conta está suspensa")


class EstacaoSemChuva(ErroAplicacao):
    def __init__(self, codigo: int) -> None:
        super().__init__(f"estação {codigo} não mede chuva")
        self.codigo = codigo


class NormalNaoEncontrada(RecursoNaoEncontrado):
    def __init__(self, mes: int) -> None:
        super().__init__(f"nenhuma normal climatológica disponível para o mês {mes}")
        self.mes = mes


class TokenInvalido(ErroAplicacao):
    """Link de descadastro adulterado, truncado ou gerado com outro segredo."""

    def __init__(self) -> None:
        super().__init__("link de descadastro inválido")
