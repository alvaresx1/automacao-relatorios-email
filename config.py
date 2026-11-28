"""Configurações da automação, lidas do arquivo .env.

Nenhum dado sensível fica no código: URLs, usuário, pastas e códigos
são definidos no .env (veja o .env.example). A senha do CRM fica no
Gerenciador de Credenciais do sistema operacional, via biblioteca keyring.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


def _obrigatoria(nome):
    valor = os.getenv(nome, "").strip()
    if not valor:
        raise RuntimeError(
            f"Variável {nome} não definida no arquivo .env (veja o .env.example)."
        )
    return valor


def _lista(texto):
    return tuple(item.strip() for item in texto.split(",") if item.strip())


# Acesso ao CRM, que abre o webmail
CRM_URL = _obrigatoria("CRM_URL")
USUARIO_CRM = _obrigatoria("CRM_USUARIO")
SERVICO_SENHA = os.getenv("KEYRING_SERVICO", "automacao_crm")

# Domínio do webmail (Outlook) aberto a partir do CRM
WEBMAIL_HOST = _obrigatoria("WEBMAIL_HOST").lower()

# Pasta onde os relatórios são salvos (uma subpasta por banco)
PASTA_DESTINO = Path(_obrigatoria("PASTA_DESTINO"))

# Perfil persistente do navegador (mantém a sessão entre execuções)
PERFIL = Path(
    os.getenv("PERFIL_NAVEGADOR", str(Path.home() / "AutomacaoOutlook" / "perfil"))
)

# Códigos de promotora buscados no robô FACTA
FACTA_CODIGOS = _lista(_obrigatoria("FACTA_CODIGOS"))

# Tipos de relatório do robô SAFRA (texto entre parênteses no assunto do e-mail)
SAFRA_TIPOS = _lista(os.getenv("SAFRA_TIPOS", "NORMAL"))
