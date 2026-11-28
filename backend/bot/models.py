"""
Modelos de dados e enums para a esteira de RFI (versão de demonstração sanitizada).
"""
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import re
import unicodedata
from typing import List, Optional, Tuple


class TipoEnergia(str, Enum):
    DEFINITIVA = "DEFINITIVA"
    PROVISORIA = "PROVISORIA"
    NENHUM = "NENHUM"


@dataclass
class DadosTemplateEnergia:
    """Dados extraídos do template Excel de energia."""
    sigla_operadora: str = ""
    titular: str = ""
    tipo_declarado: str = ""
    numero_uc: Optional[str] = None
    numero_medidor: Optional[str] = None
    concessionaria: Optional[str] = None
    tipo_fornecimento: Optional[str] = None
    id_detentora: Optional[str] = None
    data_instalacao: Optional[str] = None
    empresa: Optional[str] = None


@dataclass
class DecisaoEnergia:
    """Decisão e campos calculados pelas regras puras de energia."""
    tipo: TipoEnergia
    site_id: str = ""
    numero_uc: Optional[str] = None
    numero_medidor: Optional[str] = None
    concessionaria: Optional[str] = None
    cedente: Optional[str] = None
    justificativa: str = ""
    data_rfi: Optional[str] = None


@dataclass
class SolicitacaoRFI:
    """Dados consolidados para execução no portal da operadora."""
    site_id: str
    decisao_energia: DecisaoEnergia
    arquivos_anexos: List[Path] = field(default_factory=list)
    pasta_site: Optional[Path] = None
    id_detentora: Optional[str] = None
    id_operadora: Optional[str] = None


# Sequência oficial dos 12 estágios da esteira no CarrierPortal:
# Índices 0..4: PRE_LIBERAR_RFI
# Índice 5: LIBERAR_RFI
# Índices 6..11: POS_LIBERAR_RFI (índice >= 8 libera SignFlow em 'ELABORAR KIT')
ESTAGIOS_OFICIAIS_PORTAL = [
    "VALIDAR SCI",
    "ASSINAR FCU SHARING",
    "ELABORAR PROJETO EXECUTIVO",
    "REVISAR FCU",
    "ASSINAR FCU OBTENÇÃO",
    "LIBERAR RFI",
    "ACEITAR SITE",
    "REVISAR RFI",
    "ELABORAR KIT",
    "VALIDAR KIT",
    "REVISAR / ANEXAR DOSC KIT",
    "VALIDAR CONTRATO",
]


def normalizar_texto_estagio(texto: str) -> str:
    """Normaliza texto de estágio para comparação sem acento e em caixa alta."""
    if not texto:
        return ""
    norm = unicodedata.normalize("NFKD", str(texto))
    norm = "".join(c for c in norm if not unicodedata.combining(c)).upper().strip()
    norm = re.sub(r"[\-_/\\,;:.]+", " ", norm)
    return re.sub(r"\s+", " ", norm).strip()


def classificar_posicao_estagio_portal(estagio: str) -> Tuple[str, int, str]:
    """
    Classifica a posição de um estágio no CarrierPortal em relação a 'LIBERAR RFI'.
    Retorna: (zona, indice_0_a_11, nome_oficial)
    """
    if not estagio:
        return ("DESCONHECIDO", -1, "Desconhecido")

    norm = normalizar_texto_estagio(estagio)

    for termo in (
        "CADASTRAR PROJETO SAP",
        "REVISAR CADASTRO PROJETO",
        "VALIDAR CONTRATO SAP",
        "APROVAR WORKFLOW",
        "CONCLUIDO",
    ):
        if norm.startswith(termo):
            return ("POS_LIBERAR_RFI", 11, estagio.upper())

    padroes_estagios = [
        (0, "VALIDAR SCI", ["VALIDAR SCI", "SCI", "CADASTRAR SCI"]),
        (1, "ASSINAR FCU SHARING", ["ASSINAR FCU SHARING", "FCU SHARING", "ELABORAR FCU"]),
        (2, "ELABORAR PROJETO EXECUTIVO", ["PROJETO EXECUTIVO", "ELABORAR PROJETO"]),
        (3, "REVISAR FCU", ["REVISAR FCU", "REVISA FCU"]),
        (4, "ASSINAR FCU OBTENÇÃO", ["ASSINAR FCU OBTENCAO", "FCU OBTENCAO", "OBTENCAO"]),
        (5, "LIBERAR RFI", ["LIBERAR RFI", "LIBERA RFI"]),
        (6, "ACEITAR SITE", ["ACEITAR SITE", "ACEITE SITE"]),
        (7, "REVISAR RFI", ["REVISAR RFI", "REVISA RFI"]),
        (8, "ELABORAR KIT", ["ELABORAR KIT", "ELABORAR ANEXAR KIT", "ANEXAR KIT"]),
        (9, "VALIDAR KIT", ["VALIDAR KIT"]),
        (10, "REVISAR / ANEXAR DOSC KIT", ["REVISAR ANEXAR DOSC KIT", "DOSC KIT"]),
        (11, "VALIDAR CONTRATO", ["VALIDAR CONTRATO"]),
    ]

    for idx, nome_oficial, sinons in padroes_estagios:
        for s in sinons:
            if s in norm or norm in s:
                if idx < 5:
                    return ("PRE_LIBERAR_RFI", idx, nome_oficial)
                if idx == 5:
                    return ("LIBERAR_RFI", idx, nome_oficial)
                return ("POS_LIBERAR_RFI", idx, nome_oficial)

    return ("DESCONHECIDO", -1, estagio)
