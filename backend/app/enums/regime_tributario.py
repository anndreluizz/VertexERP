from enum import Enum


class RegimeTributario(str, Enum):
    SIMPLES = "SIMPLES"
    SIMPLES_EXCESSO = "SIMPLES_EXCESSO"
    NORMAL = "NORMAL"
    MEI = "MEI"
