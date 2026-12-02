# Fixtures do Cemaden

Respostas reais da API do PED do Cemaden (`https://sws.cemaden.gov.br/PED/rest`),
capturadas em 2026-12-01. Só os corpos das respostas foram salvos. O token e as
credenciais não fazem parte dos arquivos.

- `dados-pcd-pinheiros.txt`: `/pcds/dados_pcd?rede=11&codigo=355030853A`, das 10:00 às
  17:00 UTC, com chuva e intensidade da precipitação.
- `dados-rede-sp.txt`: `/pcds/dados_rede?rede=11&uf=SP&sensor=10`, das 14:00 às
  17:30 UTC. Foram mantidas só as linhas de 350040201A e 355030853A; a resposta
  original tinha 556 estações.
- `cadastro-amostra.json`: itens de `/pcds-cadastro/dados-cadastrais` (cadastro
  nacional) com os prefixos 355030853, 355030806, 355030822 e 350970004, que cobrem os
  casos de prefixo único, desempate pelo tipo e desempate pelo nome.
- `sem-resultado.txt`: corpo do HTTP 202 de uma consulta sem leituras.
- `erro-periodo.txt`: corpo do HTTP 400 de uma consulta de mais de 31 dias.
- `erro-token-invalido.txt`: corpo do HTTP 401 de um token inválido.
