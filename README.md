# Cursos, bolsas e vagas do Senac em Sobral

Cursos, bolsas e vagas de emprego do Senac em Sobral ficam em três sites, com uma página para cada item. Estes scripts em Python abrem as páginas, juntam datas, horários, preços e requisitos e geram um relatório para comparar tudo em um só lugar.

A página pública de cursos, [jocile.com/cursos_senac_sobral](https://jocile.com/cursos_senac_sobral), nasceu deste projeto. Hoje ela é gerada por uma versão mais nova, com Beautiful Soup, que fica no repositório do site.

## Os scripts

| Arquivo | O que coleta | Situação em 28/12/2026 |
| --- | --- | --- |
| `app.py` | cursos pagos da unidade | funciona |
| `app_vagas.py` | vagas de emprego em Sobral | funciona |
| `app_psg.py` | bolsas do Programa Senac de Gratuidade (PSG) nas unidades de Sobral | funciona |
| `comum.py` | nada: é o código que os três usam | |
| `find_latex_warnings.py` | nada: procura em arquivos Markdown os cifrões que o Quartz leria como fórmula | não testado nesta data |

> **Atenção:** o tipo de contrato vem do endereço da vaga (`/vaga/estagio/...`) e segue a classificação do site, que às vezes põe estágio em jovem aprendiz. Tipo que o script não conhece sai como `Não informado`.

## Como executar

É preciso ter Python 3.10 ou mais novo, Google Chrome e internet. Testado com Python 3.12 no Windows:

```powershell
git clone https://github.com/jocile/cursos-senacce.git
cd cursos-senacce
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --csv
.\.venv\Scripts\python.exe app_vagas.py --csv
.\.venv\Scripts\python.exe app_psg.py --csv
```

Na primeira vez, o programa baixa o ChromeDriver compatível com o seu Chrome.

| Opção | Efeito |
| --- | --- |
| nenhuma | grava só o relatório em Markdown |
| `--csv` | grava também a planilha em CSV |
| `--visivel` | mostra a janela do Chrome durante a coleta |

Cada execução substitui os arquivos anteriores: `cursos_senac_sobral.md` e `.csv`, `Vagas em Sobral.md` e `vagas_senac_sobral.csv`, `cursos_senac_sobral_psg.md` e `.csv`. Os que estão no repositório são exemplos de coletas antigas.

## Tecnologias e decisões

- **Selenium**, porque os detalhes ficam em abas que só mostram o texto depois do clique.
- **Uma falha não derruba a coleta:** se uma página demora demais, o script avisa, segue para a próxima e lista no fim o que faltou (`coletar_com_tolerancia`, em `comum.py`).
- **Texto original preservado:** preço, período e idade mínima são extraídos por expressões regulares para colunas novas. Se o site mudar o formato, a coluna nova fica vazia e o texto continua lá.
- **Datas em `AAAA-MM-DD` no CSV**, que ordenam certo na planilha, e `dd/mm/aaaa` no relatório.
- **Cifrão escapado (`\$`) no Markdown**, porque o Quartz lê `$...$` como fórmula matemática.

## Exercício sugerido

Escreva testes com pytest para `parsear_preco` e `parsear_periodo` (`app.py`) e `data_iso` (`comum.py`). Nenhuma delas abre o navegador.

**Pronto quando** 5 testes passam: preço com desconto, sem desconto, texto sem preço, período com dias da semana e data que não existe, como `31/02/2026`.

## Limites

- Os scripts dependem da estrutura dos sites. Se uma página mudar, os seletores precisam de ajuste.
- Os dados são do momento da coleta (`coletado_em`). Confirme valores e prazos na página oficial.
- O texto de uma vaga pode trazer telefone e e-mail de quem recruta. Confira antes de publicar uma coleta nova.
- Colete com moderação e respeite as regras de cada site.

## Créditos

Projeto de Jocile Serra. Os textos dos cursos e das vagas são do [Senac Ceará](https://www.ce.senac.br/): [cursos](https://cursos.ce.senac.br/unidade/senac-sobral/), [bolsas](https://psg.ce.senac.br/oportunidades/) e [vagas](https://carreiras.ce.senac.br/vagas).
