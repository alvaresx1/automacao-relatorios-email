# 📧 Automação de Relatórios Bancários por E-mail

Conjunto de robôs em **Python** com **Playwright** que baixam automaticamente os relatórios diários de "criticados" enviados por e-mail pelos bancos **C6**, **Safra** e **Facta**, e salvam cada arquivo com nome padronizado na pasta usada pela etapa seguinte do processo, que consolida todos os relatórios.

Projeto criado a partir de uma necessidade real do meu estágio de TI: os relatórios eram procurados e baixados manualmente, e-mail por e-mail, todos os dias.

> ⚠️ Versão para portfólio. Nenhuma credencial, URL interna, caminho de rede ou código de cliente está no repositório: tudo é configurado via variáveis de ambiente.

---

## ⚙️ Como funciona

```
executar.py
   ├── c6.py     → relatório CSV do C6
   ├── safra.py  → relatórios do Safra (um por tipo)
   └── facta.py  → um relatório por código de promotora
```

1. **Login no CRM** com perfil persistente do navegador (a sessão é reaproveitada entre execuções)
2. **Abre o webmail** (Outlook) a partir do CRM e aguarda o carregamento
3. **Pesquisa os e-mails** de cada banco pelo assunto
4. **Filtra por data** usando o calendário do Outlook, com confirmação da data escolhida
5. **Seleciona o e-mail mais recente** da data e **baixa o anexo**
6. **Valida o arquivo** (extensão esperada, arquivo vazio, HTML no lugar do relatório)
7. **Salva com nome padronizado**, como `C6_2026-11-27.csv` ou `FACTA_12345_2026-11-27.xlsx`

### Regras de negócio de datas

- **C6 e Safra:** baixam o dia anterior e o dia atual. **Às segundas-feiras**, recuperam também sexta, sábado e domingo.
- **Facta:** não há relatório no fim de semana, então às segundas-feiras busca sexta e segunda.

### Executor

O `executar.py` roda os três robôs **em sequência**, mede o tempo de cada um e **interrompe a execução** se algum falhar, para não deixar a pasta com dados incompletos.

---

## 🛠️ Tecnologias

- **Python 3**
- **Playwright**: automação do navegador (Chrome)
- **keyring**: senha guardada no Gerenciador de Credenciais do Windows, nunca no código
- **python-dotenv**: configurações em variáveis de ambiente
- **zoneinfo**: datas no fuso de São Paulo

---

## 🔐 Boas práticas aplicadas

- Senha fora do código, no cofre de credenciais do sistema operacional
- URLs, usuário, pastas e códigos no `.env`, que está no `.gitignore`
- Download salvo primeiro em arquivo temporário e só depois movido para o destino
- Validação do anexo antes de salvar, para evitar arquivo errado
- Logs com horário em cada etapa, para facilitar o diagnóstico de falhas

---

## ▶️ Como executar

```bash
# 1. Instale as dependências
pip install -r requirements.txt
playwright install chrome

# 2. Salve a senha do CRM no Gerenciador de Credenciais (uma única vez)
python -m keyring set automacao_crm SEU_USUARIO

# 3. Crie o arquivo de configuração e preencha
cp .env.example .env

# 4. Execute todos os robôs
python executar.py
```

---

## 🤖 Uso de Inteligência Artificial

Utilizei ferramentas de IA como apoio no desenvolvimento, para tirar dúvidas, sugerir implementações e ajudar na depuração. A definição das regras, os testes, os ajustes e a validação foram feitos e revisados por mim.

---

## 👤 Autor

**Murilo Alvares**: estagiário de TI e estudante de Sistemas de Informação
[LinkedIn](https://www.linkedin.com/in/murilo-alvares) · [GitHub](https://github.com/alvaresx1)
