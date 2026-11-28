"""Robô FACTA: busca no webmail o relatório de cada código de promotora.

Para cada data e cada código configurado em FACTA_CODIGOS, faz uma pesquisa
própria, seleciona o e-mail mais recente e baixa o anexo.
O robô para se a busca, a seleção ou o download falharem, para evitar
salvar um arquivo errado.
"""

import re
import time
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

import config
import c6 as c6

# ==========================================
# CONFIGURACOES FACTA
# ==========================================

CODIGOS = config.FACTA_CODIGOS

PASTA_FACTA = config.PASTA_DESTINO / "FACTA"

EXTENSOES_PERMITIDAS = {".csv", ".xlsx", ".xls", ".zip"}


def log(mensagem):
    c6.log(mensagem)


def datas_facta(referencia=None):
    hoje = referencia or datetime.now(c6.FUSO).date()
    if hoje.weekday() >= 5:
        raise RuntimeError("FACTA nao gera relatorios no sabado e domingo.")
    deslocamento = 3 if hoje.weekday() == 0 else 1
    return [hoje - timedelta(days=deslocamento), hoje]


def padrao_assunto(codigo):
    # O (?!\d) evita confundir 12345 com 123450, por exemplo.
    return re.compile(
        r"Criticados\s*-\s*Rob[oô]\s+FACTA\s+C[oó]digo\s+de\s+Promotora\s*-\s*"
        + re.escape(codigo) + r"(?!\d)",
        re.IGNORECASE,
    )


def localizar_busca(outlook):
    ativar = outlook.get_by_role(
        "button", name="Ativar Caixa de Texto de Pesquisa"
    ).first
    if ativar.count() and ativar.is_visible():
        ativar.click()

    limite = time.monotonic() + 60
    while time.monotonic() < limite:
        # O Outlook classico alterna botao e caixa de texto.
        candidatos = outlook.locator('input:visible, [contenteditable="true"]:visible')
        for indice in range(candidatos.count()):
            item = candidatos.nth(indice)
            caixa = item.bounding_box()
            if (caixa and caixa["x"] < 310 and caixa["y"] < 180
                    and caixa["width"] > 100):
                return item
        outlook.wait_for_timeout(350)
    raise RuntimeError("Campo de pesquisa do Outlook nao encontrado.")


def pesquisar_codigo(outlook, consulta):
    """Executa uma pesquisa nova, sem depender da rolagem da caixa de e-mails."""
    log(f"Pesquisando: {consulta}")
    campo = localizar_busca(outlook)
    campo.click()
    campo.fill(consulta)
    campo.press("Enter")
    outlook.get_by_text("Sair da pesquisa").first.wait_for(
        state="visible", timeout=60000
    )
    # O filtro de data sera aplicado em seguida, e a selecao validara
    # o assunto exato. Nao pressupoe que ja existam resultados visiveis.
    outlook.wait_for_timeout(600)


class CodigoNaoEncontrado(Exception):
    """Nenhum assunto do codigo selecionado foi encontrado na lista."""


def abrir_ultimo_do_codigo(outlook, codigo, timeout=12):
    """Seleciona a primeira ocorrencia do codigo na lista filtrada por data."""
    padrao = padrao_assunto(codigo)
    limite = time.monotonic() + timeout

    while time.monotonic() < limite:
        encontrados = []
        titulos = outlook.get_by_text(padrao)
        for indice in range(titulos.count()):
            elemento = titulos.nth(indice)
            caixa = elemento.bounding_box()
            if (caixa and 250 < caixa["x"] < 850
                    and caixa["y"] > 95 and caixa["height"] < 110):
                encontrados.append((caixa["y"], elemento))

        if encontrados:
            # O Outlook mostrou os resultados em ordem decrescente nos testes
            # anteriores: o item de menor Y e o mais recente da data.
            encontrados.sort(key=lambda item: item[0])
            encontrados[0][1].click()
            outlook.locator(':text-is("Baixar"):visible').first.wait_for(
                state="visible", timeout=20000
            )
            outlook.wait_for_timeout(450)
            log(f"Selecionado o ultimo relatorio FACTA do codigo {codigo}.")
            return

        outlook.wait_for_timeout(400)

    raise CodigoNaoEncontrado(
        f"Nao encontrei o codigo {codigo} nos resultados da data escolhida."
    )


def baixar_facta(outlook, data, codigo):
    botao = outlook.locator(':text-is("Baixar"):visible').first
    with outlook.expect_download(timeout=60000) as evento:
        botao.click()
    download = evento.value
    erro = download.failure()
    if erro:
        raise RuntimeError(f"Falha ao baixar {codigo}: {erro}")

    nome_original = Path(download.suggested_filename.replace("\\", "/")).name
    extensao = Path(nome_original).suffix.lower()
    if extensao not in EXTENSOES_PERMITIDAS:
        raise RuntimeError(f"Formato de anexo inesperado para {codigo}: {nome_original}")

    PASTA_FACTA.mkdir(parents=True, exist_ok=True)
    destino = PASTA_FACTA / f"FACTA_{codigo}_{data:%Y-%m-%d}{extensao}"

    with tempfile.NamedTemporaryFile(
        prefix=".facta_", suffix=".part", dir=PASTA_FACTA, delete=False
    ) as handle:
        temporario = Path(handle.name)

    try:
        download.save_as(str(temporario))
        tamanho = temporario.stat().st_size
        if tamanho == 0:
            log(f"AVISO: codigo {codigo} gerou arquivo vazio (0 bytes). Salvando mesmo assim.")
        else:
            with temporario.open("rb") as arquivo:
                inicio = arquivo.read(256).lstrip().lower()
            if inicio.startswith((b"<!doctype html", b"<html")):
                raise RuntimeError(f"O anexo do codigo {codigo} parece HTML, nao um relatorio.")
        temporario.replace(destino)
        log(f"Salvo: {destino.name} ({tamanho} bytes)")
    finally:
        temporario.unlink(missing_ok=True)


def main():
    datas = datas_facta()
    log("FACTA: datas " + ", ".join(f"{d:%d/%m/%Y}" for d in datas))
    log("Codigos: " + ", ".join(CODIGOS))
    log(f"Destino: {PASTA_FACTA}")

    with sync_playwright() as p:
        contexto = p.chromium.launch_persistent_context(
            user_data_dir=str(c6.PERFIL),
            channel="chrome", headless=False, accept_downloads=True,
        )
        try:
            crm = contexto.pages[0] if contexto.pages else contexto.new_page()
            crm.goto(c6.CRM_URL, wait_until="domcontentloaded", timeout=60000)
            c6.login_crm(crm)
            outlook = c6.abrir_outlook(crm, contexto)

            # Em cada data, pesquisa individualmente por codigo.
            # Evita percorrer a lista grande e virtualizada do Outlook.
            for data in datas:
                log(f"DATA FACTA: {data:%d/%m/%Y}")
                for codigo in CODIGOS:
                    log(f"Procurando codigo {codigo}...")
                    tentativas = (f"criticados facta {codigo}", codigo)

                    for indice, consulta in enumerate(tentativas):
                        pesquisar_codigo(outlook, consulta)
                        c6.filtrar_data(outlook, data)
                        try:
                            abrir_ultimo_do_codigo(
                                outlook, codigo,
                                timeout=10 if indice == 0 else 20,
                            )
                            break
                        except CodigoNaoEncontrado:
                            if indice == 0:
                                log(f"Codigo {codigo}: tentando busca apenas pelo numero...")
                            else:
                                raise RuntimeError(
                                    f"Codigo {codigo} nao localizado em {data:%d/%m/%Y}. "
                                    "Download interrompido para evitar arquivo errado."
                                )
                    baixar_facta(outlook, data, codigo)

            log("AUTOMACAO FACTA CONCLUIDA COM SUCESSO!")
        finally:
            log("Encerrando navegador...")
            contexto.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as erro:
        log(f"AUTOMACAO FACTA INTERROMPIDA: {erro}")
        raise SystemExit(1)
