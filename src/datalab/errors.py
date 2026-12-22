"""Exceções específicas do DataLab, com mensagens compreensíveis para os alunos."""

from __future__ import annotations


class DataLabError(Exception):
    """Erro base do pacote DataLab."""


class ConfigurationError(DataLabError):
    """Configuração ausente ou inválida (por exemplo, variável de ambiente)."""


class DataExtractionError(DataLabError):
    """Falha ao localizar, ler ou interpretar a origem dos dados."""


class DataValidationError(DataLabError):
    """Dados fora do formato ou dos intervalos esperados pela transformação."""


class DataLoadError(DataLabError):
    """Falha ao gravar ou consultar dados no PostgreSQL."""
