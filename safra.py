"""Robô SAFRA: baixa os relatórios de "criticados" do Safra enviados por e-mail.

Reaproveita o login, a abertura do webmail e o filtro de data do robô C6.
Para cada data, baixa um relatório de cada tipo configurado em SAFRA_TIPOS.
"""

import re
import time
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

import config

# Reutiliza as funcoes do robo C6
import c6 as c6


# ==========================================
# CONFIGURACOES
# ==========================================

BUSCA_SAFRA = "criticados safra"

DESTINO_SAFRA = config.PASTA_DESTINO / "SAFRA"

EXTENSOES_PERMITIDAS = {
    ".csv",
    ".xlsx",
    ".xls"
}


# ==========================================
# ASSUNTOS DOS RELATORIOS
# ==========================================

# Um padrão de assunto por tipo, ex.: "[ROBÔ SAFRA] - CRITICADO (USUÁRIO NORMAL)"
ASSUNTOS = {
    tipo: re.compile(
        r"ROBÔ\s*SAFRA\s*\]\s*-?\s*"
        r"CRITICADO\s*\(\s*USUÁRIO\s+" + re.escape(tipo) + r"\s*\)",
        re.IGNORECASE,
    )
    for tipo in config.SAFRA_TIPOS
}


# ==========================================
# PESQUISAR EMAILS DO SAFRA
# ==========================================

def pesquisar_safra(outlook):

    c6.log("Ativando pesquisa Safra...")

    ativar = outlook.get_by_role(
        "button",
        name="Ativar Caixa de Texto de Pesquisa"
    )

    if ativar.count() and ativar.first.is_visible():
        ativar.first.click()

    campo = None

    limite = time.monotonic() + 60

    while time.monotonic() < limite:

        candidatos = outlook.locator(
            'input:visible, '
            '[contenteditable="true"]:visible'
        )

        for i in range(candidatos.count()):

            candidato = candidatos.nth(i)
            caixa = candidato.bounding_box()

            if (
                caixa
                and caixa["x"] < 310
                and caixa["y"] < 180
                and caixa["width"] > 100
            ):
                campo = candidato
                break

        if campo is not None:
            break

        outlook.wait_for_timeout(500)

    if campo is None:
        raise RuntimeError(
            "Campo de pesquisa do Outlook nao encontrado."
        )

    campo.click()
    campo.fill(BUSCA_SAFRA)
    campo.press("Enter")

    outlook.get_by_text(
        "Sair da pesquisa"
    ).first.wait_for(
        state="visible",
        timeout=60000
    )

    outlook.get_by_text(
        re.compile(
            r"ROBÔ\s*SAFRA.*CRITICADO",
            re.IGNORECASE
        )
    ).first.wait_for(
        state="visible",
        timeout=60000
    )

    c6.log("Resultados do Safra carregados!")


# ==========================================
# SELECIONAR ULTIMO RELATORIO DO TIPO
# ==========================================

def abrir_ultimo_do_tipo(outlook, tipo):

    padrao = ASSUNTOS[tipo]

    limite = time.monotonic() + 30

    while time.monotonic() < limite:

        titulos = outlook.get_by_text(padrao)

        candidatos = []

        for i in range(titulos.count()):

            elemento = titulos.nth(i)
            caixa = elemento.bounding_box()

            if (
                caixa
                and 250 < caixa["x"] < 800
                and caixa["y"] > 130
            ):
                candidatos.append(
                    (caixa["y"], elemento)
                )

        if candidatos:

            # Primeiro da lista = mais recente
            candidatos.sort(
                key=lambda item: item[0]
            )

            primeiro = candidatos[0][1]

            primeiro.click()

            # Aguarda a opcao de download
            # sem exigir que o assunto apareca
            # novamente no painel de leitura
            botao = outlook.locator(
                ':text-is("Baixar"):visible'
            ).first

            botao.wait_for(
                state="visible",
                timeout=30000
            )

            outlook.wait_for_timeout(500)

            c6.log(
                f"Relatorio {tipo} selecionado!"
            )

            return

        outlook.wait_for_timeout(500)

    raise RuntimeError(
        f"Nenhum e-mail do tipo {tipo} "
        "encontrado na data filtrada."
    )


# ==========================================
# BAIXAR RELATORIO
# ==========================================

def baixar_tipo(outlook, data, tipo):

    c6.log(
        f"Baixando Safra {tipo}..."
    )

    botao = outlook.locator(
        ':text-is("Baixar"):visible'
    ).first

    botao.wait_for(
        state="visible",
        timeout=20000
    )

    with outlook.expect_download(
        timeout=60000
    ) as evento:

        botao.click()

    download = evento.value

    falha = download.failure()

    if falha:
        raise RuntimeError(
            f"Falha no download {tipo}: {falha}"
        )

    nome_original = Path(
        download.suggested_filename.replace(
            "\\", "/"
        )
    ).name

    extensao = Path(
        nome_original
    ).suffix.lower()

    if extensao not in EXTENSOES_PERMITIDAS:

        raise RuntimeError(
            f"Anexo inesperado para {tipo}: "
            f"{nome_original}. "
            f"Extensoes permitidas: "
            f"{sorted(EXTENSOES_PERMITIDAS)}"
        )

    DESTINO_SAFRA.mkdir(
        parents=True,
        exist_ok=True
    )

    nome_final = (
        f"SAFRA_{tipo}_{data:%Y-%m-%d}"
        f"{extensao}"
    )

    destino = DESTINO_SAFRA / nome_final

    # Salva em arquivo temporario.
    # Somente substitui o destino depois
    # que o download estiver completo.
    with tempfile.NamedTemporaryFile(
        mode="wb",
        prefix=".safra_",
        suffix=".part",
        dir=DESTINO_SAFRA,
        delete=False
    ) as handle:

        temporario = Path(handle.name)

    try:

        download.save_as(
            str(temporario)
        )

        tamanho = temporario.stat().st_size

        if tamanho == 0:
            c6.log(
                f"AVISO: O arquivo SAFRA {tipo} está vazio (0 bytes). "
                f"Download mantido. Continuando automação..."
            )

        # Verifica se nao foi baixado HTML
        # em vez do relatorio esperado.
        with temporario.open("rb") as arquivo:
            inicio = (
                arquivo.read(256)
                .lower()
                .lstrip()
            )

        if inicio.startswith(
            (b"<!doctype html", b"<html")
        ):
            raise RuntimeError(
                "O download parece conter HTML, "
                "nao um relatorio."
            )

        temporario.replace(destino)

    finally:

        temporario.unlink(
            missing_ok=True
        )

    c6.log(
        f"Download concluido: {destino}"
    )


# ==========================================
# EXECUCAO PRINCIPAL
# ==========================================

def main():

    # Mesma regra de datas do C6
    datas = c6.calcular_datas()

    c6.log(
        "Datas Safra: "
        + ", ".join(
            f"{data:%d/%m/%Y}"
            for data in datas
        )
    )

    c6.log(
        f"Pasta de destino: {DESTINO_SAFRA}"
    )

    with sync_playwright() as p:

        contexto = p.chromium.launch_persistent_context(
            user_data_dir=str(c6.PERFIL),
            channel="chrome",
            headless=False,
            accept_downloads=True
        )

        try:

            crm = (
                contexto.pages[0]
                if contexto.pages
                else contexto.new_page()
            )

            crm.goto(
                c6.CRM_URL,
                wait_until="domcontentloaded",
                timeout=60000
            )

            # Login do CRM
            c6.login_crm(crm)

            # Abre Outlook pelo CRM
            outlook = c6.abrir_outlook(
                crm,
                contexto
            )

            # Pesquisa Safra
            pesquisar_safra(outlook)

            # Processa cada data
            for data in datas:

                c6.log(
                    f"PROCESSANDO SAFRA "
                    f"{data:%d/%m/%Y}"
                )

                # Usa o calendario do C6
                # que ja foi testado
                c6.filtrar_data(
                    outlook,
                    data
                )

                # Para cada dia baixa um relatorio de cada tipo configurado
                for tipo in config.SAFRA_TIPOS:

                    abrir_ultimo_do_tipo(
                        outlook,
                        tipo
                    )

                    baixar_tipo(
                        outlook,
                        data,
                        tipo
                    )

                c6.log(
                    f"Safra {data:%d/%m/%Y} "
                    "concluido: " + " + ".join(config.SAFRA_TIPOS)
                )

            c6.log(
                "AUTOMACAO SAFRA "
                "CONCLUIDA COM SUCESSO!"
            )

        finally:

            c6.log(
                "Encerrando navegador..."
            )

            contexto.close()


# ==========================================
# INICIAR
# ==========================================

if __name__ == "__main__":

    try:
        main()

    except Exception as erro:

        c6.log(
            f"AUTOMACAO SAFRA "
            f"INTERROMPIDA: {erro}"
        )

        raise SystemExit(1)
