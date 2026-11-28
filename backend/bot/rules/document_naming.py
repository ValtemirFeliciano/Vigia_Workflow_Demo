"""
Regras puras de nomenclatura de documentos e derivação de UF.
"""
import re
import unicodedata


def limpar_nome(texto: str) -> str:
    if not texto:
        return ""
    norm = unicodedata.normalize("NFKD", str(texto)).encode("ASCII", "ignore").decode("utf-8")
    return re.sub(r"[^A-Za-z0-9_\-\s]", "", norm).strip()


def derivar_uf_site(id_operadora: str = "", id_towergrid: str = "") -> str:
    """
    Deriva a UF (2 letras) do site:
    - Se id_operadora existir e não começar por 'SN', usa id_operadora[:2].
    - Caso contrário, usa id_towergrid[:2].
    """
    op = (id_operadora or "").strip().upper()
    tw = (id_towergrid or "").strip().upper()
    if len(op) >= 2 and not op.startswith("SN") and op[:2].isalpha():
        return op[:2]
    if len(tw) >= 2 and tw[:2].isalpha():
        return tw[:2]
    return "SP"


def gerar_nome_documento_signflow(
    operadora: str,
    id_operadora: str = "",
    id_towergrid: str = "",
    municipio: str = "",
    eh_collo: bool = False,
) -> str:
    """Gera o nome padronizado de documento para envio no SignFlow."""
    op = (operadora or "").upper()
    uf = derivar_uf_site(id_operadora, id_towergrid)
    mun = limpar_nome(municipio).upper().replace(" ", "_") or "MUNICIPIO"
    if op == "OPERADORA_BETA":
        return f"[NDD]_{uf}_{id_towergrid or id_operadora}_{mun}"
    if eh_collo:
        return f"NOTIFICACAO_CONCLUSAO_OBRA_{id_operadora or id_towergrid}_{mun}"
    return f"RFI_{uf}_{id_operadora or id_towergrid}_{mun}"
