"""Robô C6: baixa o relatório de "criticados" enviado diariamente por e-mail.

Fluxo: login no CRM -> abre o webmail -> pesquisa os e-mails do C6 ->
filtra por data -> baixa o anexo CSV -> salva com nome padronizado.

Dependências: pip install -r requirements.txt
Senha do CRM (salva uma única vez no Gerenciador de Credenciais):
    python -m keyring set automacao_crm SEU_USUARIO
"""

import re
import time
import shutil
import tempfile
import keyring

from pathlib import Path
from datetime import datetime, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError,
)

import config

CRM_URL = config.CRM_URL
USUARIO_CRM = config.USUARIO_CRM
SERVICO_SENHA = config.SERVICO_SENHA
PERFIL = config.PERFIL

PASTA = config.PASTA_DESTINO / "C6"
PESQUISA = "criticados c6"
ANEXO = "criticados.csv"
FUSO = ZoneInfo("America/Sao_Paulo")

MESES = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]
DIAS = [
    "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
    "sexta-feira", "sábado", "domingo",
]


def log(mensagem):
    print(f"[{datetime.now(FUSO):%H:%M:%S}] {mensagem}", flush=True)


def calcular_datas():
    hoje = datetime.now(FUSO).date()
    deslocamentos = [3, 2, 1, 0] if hoje.weekday() == 0 else [1, 0]
    return [hoje - timedelta(days=n) for n in deslocamentos]


def login_crm(crm):
    log("Verificando login do CRM...")
    campo_senha = crm.locator('input[type="password"]:visible').first
    try:
        campo_senha.wait_for(state="visible", timeout=12000)
    except PlaywrightTimeoutError:
        log("Sessão existente ou formulário de login não exibido.")
        return

    senha = keyring.get_password(SERVICO_SENHA, USUARIO_CRM)
    if not senha:
        raise RuntimeError("Senha não cadastrada no Gerenciador de Credenciais do Windows.")

    campo_usuario = crm.locator(
        'input[type="email"]:visible,'
        'input[name*="usuario" i]:visible,'
        'input[name*="user" i]:visible,'
        'input[name*="login" i]:visible,'
        'input[type="text"]:visible'
    ).first
    campo_usuario.wait_for(state="visible", timeout=15000)
    campo_usuario.fill(USUARIO_CRM)
    campo_senha.fill(senha)

    botao = crm.locator(
        'button[type="submit"]:visible, input[type="submit"]:visible'
    ).first
    if botao.count():
        botao.click()
    else:
        crm.get_by_role(
            "button", name=re.compile(r"entrar|acessar|login", re.I)
        ).first.click()
    log("Login enviado ao CRM.")


def eh_outlook(pagina):
    host = (urlparse(pagina.url).hostname or "").lower()
    return host == config.WEBMAIL_HOST or host.endswith("." + config.WEBMAIL_HOST)


def abrir_outlook(crm, contexto):
    botao = crm.get_by_text("E-Mail", exact=True).first
    botao.wait_for(state="visible", timeout=120000)
    outlook = next((pagina for pagina in contexto.pages if eh_outlook(pagina)), None)

    if outlook is None:
        log("Abrindo Outlook pelo CRM...")
        botao.click()
        limite = time.monotonic() + 120
        while time.monotonic() < limite:
            outlook = next((pagina for pagina in contexto.pages if eh_outlook(pagina)), None)
            if outlook is not None:
                break
            crm.wait_for_timeout(500)

    if outlook is None:
        raise RuntimeError("Outlook não foi encontrado.")

    outlook.bring_to_front()
    outlook.get_by_text("Novo", exact=True).first.wait_for(
        state="visible", timeout=120000
    )
    log("Outlook carregado!")
    return outlook


def pesquisar_c6(outlook):
    log("Ativando pesquisa...")
    botao = outlook.get_by_role(
        "button", name="Ativar Caixa de Texto de Pesquisa"
    )
    if botao.count() and botao.first.is_visible():
        botao.first.click()

    campo = None
    limite = time.monotonic() + 60
    while time.monotonic() < limite:
        candidatos = outlook.locator('input:visible, [contenteditable="true"]:visible')
        for i in range(candidatos.count()):
            candidato = candidatos.nth(i)
            caixa = candidato.bounding_box()
            if (
                caixa and caixa["x"] < 310 and caixa["y"] < 180
                and caixa["width"] > 100
            ):
                campo = candidato
                break
        if campo is not None:
            break
        outlook.wait_for_timeout(500)

    if campo is None:
        raise RuntimeError("Campo de pesquisa não encontrado.")

    campo.click()
    campo.fill(PESQUISA)
    campo.press("Enter")
    outlook.get_by_text("Sair da pesquisa").first.wait_for(
        state="visible", timeout=60000
    )
    outlook.get_by_text(
        re.compile(r"ROBÔ.*C6.*CRITICADOS.*C6", re.I)
    ).first.wait_for(state="visible", timeout=60000)
    log("Resultados do C6 carregados!")


# Filtro de data do Outlook: clica no intervalo, localiza os campos "De" e "Até"
# pelo aria-label e abre o calendário com novas tentativas quando necessário.

def botoes_datas(outlook):

    # Seleciona apenas os campos de calendário
    # e ignora menus, inclusive o perfil.
    candidatos = outlook.locator(
        'button[role="combobox"]'
        '[aria-haspopup="true"]'
        '[aria-label]:visible'
    )

    encontrados = []

    for i in range(candidatos.count()):

        botao = candidatos.nth(i)

        nome = botao.get_attribute(
            "aria-label"
        ) or ""

        # Exemplo:
        # sexta-feira, 6 de novembro de 2026
        if re.fullmatch(
            r"(?:segunda-feira|terça-feira|quarta-feira|"
            r"quinta-feira|sexta-feira|sábado|domingo),"
            r"\s*\d{1,2} de "
            r"(?:janeiro|fevereiro|março|abril|maio|"
            r"junho|julho|agosto|setembro|outubro|"
            r"novembro|dezembro) de \d{4}",
            nome.strip(),
            re.I
        ):
            encontrados.append(botao)

    if len(encontrados) != 2:

        raise RuntimeError(
            "Não encontrei exatamente os dois "
            "campos de data do Outlook."
        )

    # Primeiro: De
    # Segundo: a
    return encontrados[0], encontrados[1]



def selecionar_data(outlook, botao, data):
    log(f"Selecionando data: {data:%d/%m/%Y}")
    celulas = outlook.locator('abbr[role="gridcell"]:visible')

    for tentativa in range(1, 4):
        if celulas.count() > 0:
            break
        log(f"Tentativa {tentativa} de abrir calendário...")
        botao.wait_for(state="visible", timeout=15000)
        botao.click()
        try:
            celulas.first.wait_for(state="visible", timeout=5000)
            break
        except PlaywrightTimeoutError:
            log("Calendário não apareceu.")
    else:
        raise RuntimeError("Calendário não abriu após 3 tentativas.")

    for _ in range(25):
        mes_atual, ano_atual = None, None
        for i in range(celulas.count()):
            celula = celulas.nth(i)
            if celula.inner_text().strip() != "15":
                continue
            rotulo = celula.get_attribute("aria-label") or ""
            encontrado = re.search(r"\b15 de ([a-zç]+) de (\d{4})", rotulo, re.I)
            if encontrado and encontrado.group(1).lower() in MESES:
                mes_atual = MESES.index(encontrado.group(1).lower()) + 1
                ano_atual = int(encontrado.group(2))
                break
        if mes_atual is None:
            raise RuntimeError("Não consegui identificar o mês exibido no calendário.")
        atual = ano_atual * 12 + mes_atual
        desejado = data.year * 12 + data.month
        if atual == desejado:
            break
        seletor = (
            'button:has(span.ms-Icon--ChevronLeft):visible'
            if atual > desejado
            else 'button:has(span.ms-Icon--ChevronRight):visible'
        )
        outlook.locator(seletor).last.click()
        outlook.wait_for_timeout(300)
    else:
        raise RuntimeError("Não foi possível navegar até o mês desejado.")

    rotulo_dia = (
        f"{DIAS[data.weekday()]}, {data.day} de "
        f"{MESES[data.month - 1]} de {data.year}"
    )
    dia = outlook.locator(
        f'abbr[role="gridcell"][aria-label="{rotulo_dia}"]:visible'
    )
    dia.wait_for(state="visible", timeout=15000)
    dia.click()
    log(f"Data escolhida: {data:%d/%m/%Y}")


def filtrar_data(outlook, data):
    log(f"Filtrando {data:%d/%m/%Y}")
    opcao = outlook.locator('label[title="Selecione intervalo"]')
    opcao.wait_for(state="visible", timeout=15000)
    opcao.click()

    inicio, fim = botoes_datas(outlook)
    selecionar_data(outlook, inicio, data)
    inicio, fim = botoes_datas(outlook)
    selecionar_data(outlook, fim, data)

    inicio, fim = botoes_datas(outlook)
    esperado = f"{data.day} de {MESES[data.month - 1]} de {data.year}"
    for botao in (inicio, fim):
        rotulo = botao.get_attribute("aria-label") or ""
        if esperado not in rotulo:
            raise RuntimeError("Data do calendário não confirmada: " + rotulo)
    log("Datas do intervalo confirmadas.")
    outlook.wait_for_timeout(1500)


def abrir_primeiro_relatorio(outlook):
    assunto = outlook.get_by_text(re.compile(r"ROBÔ\s*C6.*CRITICADOS\s*C6", re.I))
    limite = time.monotonic() + 20
    while time.monotonic() < limite:
        encontrados = []
        for i in range(assunto.count()):
            elemento = assunto.nth(i)
            caixa = elemento.bounding_box()
            if caixa and 250 < caixa["x"] < 1050 and caixa["y"] > 130:
                encontrados.append((caixa["y"], elemento))
        if encontrados:
            encontrados.sort(key=lambda item: item[0])
            encontrados[0][1].click()
            outlook.get_by_text(ANEXO, exact=True).first.wait_for(
                state="visible", timeout=20000
            )
            log("Relatório selecionado!")
            return
        outlook.wait_for_timeout(500)
    raise RuntimeError("Nenhum relatório encontrado para esta data.")


def baixar(outlook, data):
    log("Iniciando download...")
    botao = outlook.locator(':text-is("Baixar"):visible').first
    botao.wait_for(state="visible", timeout=20000)
    with outlook.expect_download(timeout=60000) as evento:
        botao.click()
    download = evento.value
    erro = download.failure()
    if erro:
        raise RuntimeError(f"Falha no download: {erro}")
    if download.suggested_filename.lower() != ANEXO:
        raise RuntimeError("Anexo inesperado: " + download.suggested_filename)

    PASTA.mkdir(parents=True, exist_ok=True)
    destino = PASTA / f"C6_{data:%Y-%m-%d}.csv"
    with tempfile.TemporaryDirectory() as temp:
        arquivo = Path(temp) / ANEXO
        download.save_as(str(arquivo))
        if arquivo.stat().st_size == 0:
            raise RuntimeError("O arquivo baixado está vazio.")
        shutil.copy2(arquivo, destino)
    log(f"Download concluído: {destino}")


def main():
    datas = calcular_datas()
    log("Datas necessárias: " + ", ".join(f"{d:%d/%m/%Y}" for d in datas))
    with sync_playwright() as p:
        contexto = p.chromium.launch_persistent_context(
            user_data_dir=str(PERFIL),
            channel="chrome",
            headless=False,
            accept_downloads=True,
        )
        try:
            crm = contexto.pages[0] if contexto.pages else contexto.new_page()
            crm.goto(CRM_URL, wait_until="domcontentloaded", timeout=60000)
            login_crm(crm)
            outlook = abrir_outlook(crm, contexto)
            pesquisar_c6(outlook)

            for data in datas:
                log(f"PROCESSANDO {data:%d/%m/%Y}")
                filtrar_data(outlook, data)
                abrir_primeiro_relatorio(outlook)
                baixar(outlook, data)  # Sem confirmação manual
                log(f"Data {data:%d/%m/%Y} concluída.")
            log("AUTOMAÇÃO C6 FINALIZADA COM SUCESSO!")
        finally:
            log("Encerrando navegador...")
            contexto.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:
        log(f"AUTOMAÇÃO INTERROMPIDA: {erro}")
        raise SystemExit(1)
