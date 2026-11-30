# Fixtures da ANA

## Capturas da API

`inventario-real.json` e `medicoes-adotadas-reais.json` foram capturados do
HidroWebService da ANA em 2026-11-29. O primeiro é uma amostra compacta com
o registro real da estação 15400000, extraído da resposta de inventário da UF de
Rondônia; o segundo contém 95 leituras adotadas da mesma estação, consultadas
com `DATA_LEITURA` e `HORA_24`.

- Inventário: `HidroInventarioEstacoes/v1`, filtro `Unidade Federativa=RO`;
  foi mantido somente o registro da estação 15400000, sem os outros 429 itens.
- Medições: `HidroinfoanaSerieTelemetricaAdotada/v1`, filtros
  `Código da Estação=15400000`, `Tipo Filtro Data=DATA_LEITURA`,
  `Data de Busca=2026-11-29` e `Range Intervalo de busca=HORA_24`.

As capturas foram feitas com autenticação, mas somente os corpos das respostas de
inventário e medições foram salvos. O token de sessão e as credenciais não fazem
parte dos arquivos versionados. A fixture `autenticacao.json` usa um token de
teste e não é uma captura real.

## Exemplos sintéticos

Os demais arquivos são cenários montados para exercitar formatos e falhas que não
precisam depender de uma resposta específica da ANA:

- `inventario-ro.json` e `inventario-sp-item-unico.json`: `items` como lista e
  como objeto único;
- `medicoes-adotadas.json`: valores para as três grandezas e estados de
  consistência conhecidos;
- `medicoes-com-registro-invalido.json`: um registro inválido seguido por um
  válido.

Os testes usam as capturas reais para validar o mapeamento de dados da fonte e
mantêm os exemplos sintéticos para testar casos de borda de forma determinística.
