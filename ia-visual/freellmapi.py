"""Cliente FreeLLMAPI para a IA visual do PoE 2 (Joao, 08/12/2026).

FreeLLMAPI (https://github.com/tashfeenahmed/freellmapi, MIT) e um
roteador auto-hospedado que agrega os free tiers de varios provedores
de LLM (Google, Groq, Cerebras, ...) num unico endpoint compativel
com a API da OpenAI (http://localhost:3001/v1). Ele NAO vem instalado:
o Joao instala (Docker ou .exe) e cadastra as proprias chaves gratis
no painel dele; nada de credencial fica neste arquivo.

USO NESTE PROJETO (so OFFLINE, entre rodadas — nunca no tick de
combate, que roda a ~70 ms e nao pode esperar uma resposta de LLM):
analisar o log/resumo da ultima rodada e sugerir UM ajuste concreto
de config (ex.: "aumentar a janela do painel"). A IA visual continua
jogando so com visao por cor + OCR + regras; o LLM so aconselha.

Desligado por padrao: sem as variaveis de ambiente FREELLMAPI_BASE_URL
e FREELLMAPI_KEY, consultar() devolve None sem tocar na rede.

Ponytail (escada de decisao — o menor codigo que resolve): so stdlib
(urllib/json/os), sem nenhuma dependencia nova; reusa o formato
OpenAI /v1/chat/completions que o FreeLLMAPI expoe.
"""
import json
import os
import urllib.request
import urllib.error

BASE_URL = os.environ.get("FREELLMAPI_BASE_URL", "http://localhost:3001/v1")
API_KEY = os.environ.get("FREELLMAPI_KEY", "")
MODELO_PADRAO = os.environ.get("FREELLMAPI_MODELO", "auto")


def ativado():
    """True so quando o Joao configurou o endpoint + chave."""
    return bool(BASE_URL and API_KEY)


def consultar(prompt, modelo=None, timeout=60):
    """Uma pergunta ao LLM via FreeLLMAPI. Devolve o texto ou None
    (desligado, sem rede, erro, resposta fora do formato)."""
    if not ativado():
        return None
    corpo = json.dumps({
        "model": modelo or MODELO_PADRAO,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
    }).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL.rstrip("/") + "/chat/completions",
        data=corpo,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + API_KEY},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            dados = json.loads(resp.read().decode("utf-8"))
        return dados["choices"][0]["message"]["content"]
    except Exception:
        return None


PROMPT_ANALISE = (
    "Voce analisa o log da ultima rodada da IA visual do Path of Exile 2 "
    "(personagem Darkmaister, Guerreiro). Responda SOMENTE com um JSON "
    "neste formato exato, sem nenhum outro texto: "
    '{"ajuste": "<o que mudar em ia-config.json>", '
    '"motivo": "<evidencia do log em uma frase>", '
    '"risco": "baixo/medio/alto"}. '
    "Se nao houver nada concreto para mudar, responda "
    '{"ajuste": "", "motivo": "nada concreto", "risco": "baixo"}. '
    "Log da rodada:\n{log}\nResumo:\n{resumo}"
)


def analisar_rodada(log_path, resumo_path=None, ultimas_linhas=120):
    """Le o log/resumo da rodada e pede UM ajuste ao LLM.
    Devolve o dict do JSON ou None (desligado ou sem resposta)."""
    if not ativado():
        return None
    try:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            linhas = f.readlines()[-ultimas_linhas:]
        log = "".join(linhas)
    except Exception:
        return None
    resumo = ""
    if resumo_path:
        try:
            with open(resumo_path, encoding="utf-8") as f:
                resumo = f.read()[-2000:]
        except Exception:
            resumo = ""
    texto = consultar(PROMPT_ANALISE.replace("{log}", log)
                                   .replace("{resumo}", resumo))
    if not texto:
        return None
    try:
        return json.loads(texto[texto.index("{"):texto.rindex("}") + 1])
    except Exception:
        return None
