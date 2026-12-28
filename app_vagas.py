"""Captura as vagas de emprego do Senac Ceará para a cidade de Sobral."""

import logging
import re
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from comum import (
    Secao,
    coletar_com_tolerancia,
    compactar,
    configurar_log,
    criar_driver,
    datas_para_iso,
    ler_argumentos,
    normalizar_rotulo,
    relatar_falhas,
    salvar_csv,
    salvar_markdown,
    texto,
)

URL = "https://carreiras.ce.senac.br/vagas"
CIDADE = "Sobral"
PASTA = Path(__file__).resolve().parent
ARQUIVO_CSV = PASTA / "vagas_senac_sobral.csv"
ARQUIVO_MARKDOWN = PASTA / "Vagas em Sobral.md"  # Nome modificado conforme modelo

SELETOR_LINKS_VAGAS = 'a[href*="/vaga/"]'
TEXTO_CARREGANDO = "Buscando vagas"
XPATH_CARREGAR_MAIS = (
    "//button[contains(., 'Carregar mais') or contains(., 'Ver mais') "
    "or contains(., 'Mostrar mais')]"
)
TEXTOS_SEM_VAGAS = ("nenhuma vaga", "não encontramos", "sem vagas")
SELETOR_DETALHES = "main"

CAMPOS = [
    "curso",  # 'curso' é usado pelo comum.py como título/cargo principal
    "url",
    "empresa",
    "cidade",
    "area",
    "tipo_contrato",
    "modalidade",
    "salario",
    "escolaridade",
    "carga_horaria",
    "quantidade_vagas",
    "data_publicacao",
    "data_encerramento",
    "descricao",
    "atividades_exigencias",
    "requisitos_curtos",
    "beneficios",
    "mais_informacoes",
    "coletado_em",
]

ROTULOS_CAMPOS = {
    "empresa": "empresa",
    "cidade": "cidade",
    "local": "cidade",
    "localidade": "cidade",
    "área": "area",
    "area": "area",
    "departamento": "area",
    "tipo de contratação": "tipo_contrato",
    "tipo de contrato": "tipo_contrato",
    "contrato": "tipo_contrato",
    "regime de contratação": "tipo_contrato",
    "modalidade": "modalidade",
    "salário": "salario",
    "salario": "salario",
    "remuneração": "salario",
    "escolaridade": "escolaridade",
    "formação": "escolaridade",
    "carga horária": "carga_horaria",
    "horário": "carga_horaria",
    "jornada": "carga_horaria",
    "quantidade de vagas": "quantidade_vagas",
    "vagas": "quantidade_vagas",
    "data de publicação": "data_publicacao",
    "publicada em": "data_publicacao",
    "data de encerramento": "data_encerramento",
    "encerra em": "data_encerramento",
    "descrição": "descricao",
    "descrição da vaga": "descricao",
    "atividades e exigências": "atividades_exigencias",
    "atividades": "atividades_exigencias",
    "responsabilidades": "atividades_exigencias",
    "requisitos": "requisitos_curtos",
    "benefícios": "beneficios",
    "beneficios": "beneficios",
    "mais informações": "mais_informacoes",
    "horários": "carga_horaria",
    "modelo de trabalho": "modalidade",
}

# O tipo aparece no endereço da vaga: /vaga/<tipo>/<número>/<nome>.
TIPOS_CONTRATO = {
    "efetiva": "Efetiva (CLT)",
    "estagio": "Estágio",
    "jovem-aprendiz": "Jovem aprendiz",
    "pessoa-juridica-pj": "Pessoa Jurídica (PJ)",
}
TIPO_DESCONHECIDO = "Não informado"

# Textos de rodapé/ações da página que nunca fazem parte de um campo.
RUIDO = (
    "Compartilhe com um(a) amigo(a)",
    "Compartilhe",
    "Interessado nesta vaga?",
    "Candidate-se agora e dê o próximo passo na sua carreira!",
    "Faça login e se candidate",
    "Detalhes da Vaga",
)

# Rótulos que aparecem na MESMA linha do valor, sem ':' (ex.: "Horários 12X36").
ROTULOS_INLINE = ("Horários", "Modelo de trabalho")

CAMPOS_DATA = ("data_publicacao", "data_encerramento")

# Adaptado para refletir exatamente os callouts internos do Markdown
SECOES = [
    Secao("descricao", "Descrição", "abstract", aberta=True),
    Secao("atividades_exigencias", "Atividades e Exigências", "example"),
    Secao("beneficios", "Benefícios", "tip"),
    Secao("mais_informacoes", "Mais informações", "warning"),
]

# Modificado para refletir as colunas: Empresa, Contratação, Salário, Carga horária
RESUMO_MARKDOWN = [
    ("empresa", "Empresa"),
    ("tipo_contrato", "Contratação"),
    ("salario", "Salário"),
    ("carga_horaria", "Carga horária"),
]

log = logging.getLogger(__name__)


def gerar_ancoras(titulos: Sequence[str]) -> list[str]:
    """Âncoras que o GitHub cria para os títulos, na ordem em que aparecem.

    O GitHub mantém os acentos, tira a pontuação e troca cada espaço por um
    hífen, sem juntar os repetidos: 'CAIXA - LOJA' -> 'caixa---loja'. Títulos
    iguais ganham '-1', '-2'...
    """
    vistas: Counter[str] = Counter()
    ancoras = []
    for titulo in titulos:
        base = re.sub(r"[^\w\s-]", "", titulo.lower()).replace(" ", "-")
        ancoras.append(f"{base}-{vistas[base]}" if vistas[base] else base)
        vistas[base] += 1
    return ancoras


def tipo_pelo_endereco(url: str) -> str:
    """'.../vaga/estagio/914/...' -> 'Estágio'."""
    achado = re.search(r"/vaga/([^/]+)/", url)
    return TIPOS_CONTRATO.get(achado.group(1) if achado else "", TIPO_DESCONHECIDO)


def limpar_conteudo(conteudo: str) -> str:
    """Remove ruído da página e separa rótulos que vêm colados ao valor."""
    for fragmento in RUIDO:
        conteudo = conteudo.replace(fragmento, "\n")
    for rotulo in ROTULOS_INLINE:
        # "R$ 1621.00 Horários 12X36" -> "R$ 1621.00\nHorários: 12X36"
        conteudo = re.sub(rf"\s*{rotulo}\s+", f"\n{rotulo}: ", conteudo)
    return conteudo


def extrair_campos(conteudo: str) -> dict[str, str]:
    campos: dict[str, list[str]] = {}
    atual: str | None = None

    for linha in (l.strip() for l in conteudo.splitlines()):
        if not linha:
            continue
        rotulo, separador, valor = linha.partition(":")
        chave = ROTULOS_CAMPOS.get(normalizar_rotulo(rotulo)) if separador else None
        if chave is None:
            chave = ROTULOS_CAMPOS.get(normalizar_rotulo(linha))
            valor = ""
        if chave:
            atual = chave
            campos.setdefault(atual, [])
            if valor.strip():
                campos[atual].append(valor.strip())
        elif atual:
            campos[atual].append(linha)

    return {chave: "\n".join(linhas) for chave, linhas in campos.items() if linhas}


def esperar_lista_carregar(driver: webdriver.Chrome, wait: WebDriverWait) -> None:
    xpath = f"//*[contains(normalize-space(text()), '{TEXTO_CARREGANDO}')]"
    wait.until(lambda navegador: not navegador.find_elements(By.XPATH, xpath))


def contar_vagas(driver: webdriver.Chrome) -> int:
    return len(driver.find_elements(By.CSS_SELECTOR, SELETOR_LINKS_VAGAS))


def expandir_lista(
    driver: webdriver.Chrome, limite: int = 50, espera: int = 10
) -> None:
    """Clica em 'Carregar mais' até a lista parar de crescer."""
    for rodada in range(1, limite + 1):
        botoes = [
            b
            for b in driver.find_elements(By.XPATH, XPATH_CARREGAR_MAIS)
            if b.is_displayed() and b.is_enabled()
        ]
        if not botoes:
            log.info("Lista completa: %d vagas.", contar_vagas(driver))
            return

        antes = contar_vagas(driver)
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});arguments[0].click();",
            botoes[0],
        )
        try:
            WebDriverWait(driver, espera).until(
                lambda navegador, antes=antes: contar_vagas(navegador) > antes
            )
        except TimeoutException:
            log.warning(
                "Rodada %d: o botão foi clicado, mas a lista não cresceu em %ds "
                "(%d vagas). A lista pode estar incompleta.",
                rodada,
                espera,
                antes,
            )
            return

    log.warning("Limite de %d rodadas atingido; pode haver mais vagas.", limite)


def listar_vagas(driver: webdriver.Chrome, wait: WebDriverWait) -> dict[str, str]:
    # Adicionando filtro de cidade na URL principal
    driver.get(f"{URL}?cidade={CIDADE}")

    try:
        esperar_lista_carregar(driver, wait)
    except TimeoutException:
        pass

    try:
        wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, SELETOR_LINKS_VAGAS))
        )
    except TimeoutException:
        pagina = texto(driver, "body").casefold()
        if any(frase in pagina for frase in TEXTOS_SEM_VAGAS):
            return {}
        raise RuntimeError("Nenhum link de vaga foi encontrado.") from None

    expandir_lista(driver)

    vagas: dict[str, str] = {}
    for link in driver.find_elements(By.CSS_SELECTOR, SELETOR_LINKS_VAGAS):
        url_vaga = (link.get_attribute("href") or "").split("#")[0]
        titulo = compactar(link.text) or compactar(link.get_attribute("title") or "")
        if url_vaga and url_vaga not in vagas:
            vagas[url_vaga] = titulo
    return vagas


def capturar_detalhes(
    driver: webdriver.Chrome, wait: WebDriverWait, url: str, titulo: str
) -> dict[str, str]:
    driver.get(url)
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, SELETOR_DETALHES)))

    try:
        esperar_lista_carregar(driver, wait)
    except TimeoutException:
        pass

    vaga = texto(driver, "h1") or titulo or compactar(driver.title.split("|")[0])
    vaga = re.sub(r"^Senac Ceará\s*-\s*Detalhes da Vaga:\s*", "", vaga).strip()

    detalhes = {"curso": vaga, "url": url}
    detalhes.update(extrair_campos(limpar_conteudo(texto(driver, SELETOR_DETALHES))))

    detalhes.setdefault("cidade", CIDADE)
    detalhes.setdefault("empresa", "Senac / Parceiro")
    detalhes.setdefault("tipo_contrato", tipo_pelo_endereco(url))
    detalhes.setdefault("salario", "A combinar")

    return detalhes


def ficha_vaga(vaga: dict[str, str]) -> tuple[str, list[str]]:
    """Gera o bloco superior do callout igual ao template modelo."""
    cidade = compactar(vaga.get("cidade", CIDADE))
    area = compactar(vaga.get("area", ""))

    titulo = f"{cidade}, CE"
    if area:
        titulo += f" · {area}"

    linhas = []
    if tc := compactar(vaga.get("tipo_contrato", "")):
        linhas.append(f"**Tipo de contratação:** {tc}")
    if sal := compactar(vaga.get("salario", "")):
        linhas.append(f"**Salário:** {sal}")
    if ch := compactar(vaga.get("carga_horaria", "")):
        linhas.append(f"**Horário:** {ch}")
    if mod := compactar(vaga.get("modalidade", "")):
        linhas.append(f"**Modalidade:** {mod}")
    if req := compactar(vaga.get("requisitos_curtos", vaga.get("escolaridade", ""))):
        # Exibe os requisitos de forma mais resumida no cabeçalho
        linhas.append(f"**Requisitos:** {req.split(chr(10))[0]}")

    return titulo, linhas


def main() -> None:
    args = ler_argumentos(__doc__)
    configurar_log()
    driver = criar_driver(visivel=args.visivel)

    try:
        wait = WebDriverWait(driver, 20)

        vagas_por_url = listar_vagas(driver, wait)
        if not vagas_por_url:
            print(f"Nenhuma vaga para {CIDADE} no momento.")
            return

        coletado_em = datetime.now().strftime("%Y-%m-%d %H:%M")
        vagas, falhas = coletar_com_tolerancia(
            list(vagas_por_url.items()),
            coletar=lambda item: capturar_detalhes(driver, wait, item[0], item[1]),
            descrever=lambda item: (item[1] or item[0], item[0]),
        )
        if not vagas:
            raise RuntimeError("Nenhuma vaga foi coletada.")

        for vaga in vagas:
            vaga["coletado_em"] = coletado_em

        # Datas em ISO: usadas na tabela de resumo e, se pedido, no CSV.
        vagas_csv = [datas_para_iso(vaga, CAMPOS_DATA) for vaga in vagas]

        # Na tabela de resumo, a URL vira âncora local para o callout da vaga.
        vagas_resumo_ancora = []
        ancoras = gerar_ancoras([vaga["curso"] for vaga in vagas_csv])
        for vaga, ancora in zip(vagas_csv, ancoras):
            vagas_resumo_ancora.append({**vaga, "url": f"#{ancora}"})

        salvar_markdown(
            ARQUIVO_MARKDOWN,
            cabecalho=[
                f"# Vagas do Senac Ceará - {CIDADE}",
                "",
                f"Catálogo consultado em [Carreiras Senac Ceará]({URL}).",
                "",
                f"**Coletado em:** {coletado_em}",
                "",
            ],
            rotulo_link="Abrir página da vaga",
            registros=vagas,
            ficha=ficha_vaga,
            secoes=SECOES,
            resumo=RESUMO_MARKDOWN,
            registros_resumo=vagas_resumo_ancora,
            rotulo_resumo="Cargo",
            frontmatter={
                "tags": ["senac", "vagas", CIDADE.lower()],
                "unidade": f"Senac {CIDADE}",
                "coletado_em": coletado_em,
            },
        )
        arquivos = [ARQUIVO_MARKDOWN]

        if args.csv:
            salvar_csv(ARQUIVO_CSV, CAMPOS, vagas_csv)
            arquivos.append(ARQUIVO_CSV)

        print(f"{len(vagas)} vagas salvas em " + " e ".join(map(str, arquivos)))
        relatar_falhas(falhas)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
