"""Testes estáticos do portal (página inicial) e da configuração do Nginx."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PORTAL_DIR = PROJECT_ROOT / "portal"
INDEX_PATH = PORTAL_DIR / "index.html"
NGINX_CONF_PATH = PROJECT_ROOT / "infrastructure" / "portal" / "nginx.conf"
COMPOSE_PATH = PROJECT_ROOT / "compose.yaml"
GITHUB_REPO = "https://github.com/myerco/projeto-ciencia-de-dados"


class PortalParser(HTMLParser):
    """Coleta tags, atributos, ids e texto do HTML do portal."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.ids: list[str] = []
        self.text_parts: list[str] = []
        self._in_title = False
        self.title = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name: value or "" for name, value in attrs}
        self.tags.append((tag, attributes))
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        self.text_parts.append(data)
        if self._in_title:
            self.title += data

    def by_tag(self, tag: str) -> list[dict[str, str]]:
        return [attrs for name, attrs in self.tags if name == tag]

    @property
    def text(self) -> str:
        return " ".join(self.text_parts)


def _parse_portal() -> PortalParser:
    parser = PortalParser()
    parser.feed(INDEX_PATH.read_text(encoding="utf-8"))
    parser.close()
    return parser


def test_portal_files_exist() -> None:
    expected = [
        INDEX_PATH,
        PORTAL_DIR / "assets" / "css" / "style.css",
        PORTAL_DIR / "assets" / "js" / "main.js",
        PORTAL_DIR / "assets" / "img" / "logo-datalab.svg",
        PORTAL_DIR / "assets" / "img" / "hero-data-lab.svg",
        NGINX_CONF_PATH,
    ]
    for path in expected:
        assert path.is_file(), f"Arquivo do portal não encontrado: {path}"


def test_index_has_basic_structure_and_accessibility() -> None:
    html = INDEX_PATH.read_text(encoding="utf-8")
    parser = _parse_portal()

    assert html.lstrip().lower().startswith("<!doctype html>")
    assert any(attrs.get("lang") == "pt-BR" for attrs in parser.by_tag("html"))
    assert "DataLab" in parser.title
    assert any(
        attrs.get("name") == "description" and "DataLab" in attrs.get("content", "")
        for attrs in parser.by_tag("meta")
    )
    assert len(parser.by_tag("h1")) == 1
    assert "Bem-vindo ao DataLab" in parser.text
    assert "pgAdmin" in parser.text
    assert "Ferramentas complementares" in parser.text
    assert any(attrs.get("id") == "conteudo" for attrs in parser.by_tag("main"))
    assert any(attrs.get("class") == "skip-link" for attrs in parser.by_tag("a"))
    assert len(parser.ids) == len(set(parser.ids)), "Há ids duplicados no HTML do portal."


def test_portal_links_to_lab_tools_and_documentation() -> None:
    parser = _parse_portal()
    hrefs = {attrs.get("href", "") for attrs in parser.by_tag("a")}

    expected_links = {
        "http://localhost:5050",
        "http://localhost:8888/lab",
        "http://localhost:8080",
        "http://localhost:8888/lab/tree/notebooks/01_ciencia_de_dados_com_dados_ficticios.ipynb",
        GITHUB_REPO,
        f"{GITHUB_REPO}/blob/main/README.md",
        f"{GITHUB_REPO}/blob/main/docs/aluno.md",
        f"{GITHUB_REPO}/blob/main/docs/professor.md",
        f"{GITHUB_REPO}/blob/main/docs/arquitetura.md",
        f"{GITHUB_REPO}/blob/main/docs/configuracao.md",
        f"{GITHUB_REPO}/blob/main/docs/seguranca.md",
        f"{GITHUB_REPO}/blob/main/docs/ferramentas.md",
        f"{GITHUB_REPO}/blob/main/docs/infraestrutura-online.md",
    }
    missing = expected_links - hrefs
    assert not missing, f"Links esperados ausentes no portal: {sorted(missing)}"


def test_local_assets_exist_and_no_external_assets_are_loaded() -> None:
    parser = _parse_portal()

    local_references: list[str] = []
    for tag in ("img", "script"):
        for attrs in parser.by_tag(tag):
            if "src" in attrs:
                local_references.append(attrs["src"])
    for attrs in parser.by_tag("link"):
        if "href" in attrs:
            local_references.append(attrs["href"])

    assert local_references
    for reference in local_references:
        parsed = urlparse(reference)
        assert not parsed.scheme and not parsed.netloc, f"Asset externo não permitido: {reference}"
        target = (PORTAL_DIR / reference).resolve()
        assert target.is_relative_to(PORTAL_DIR.resolve()), f"Caminho fora do portal: {reference}"
        assert target.is_file(), f"Asset local ausente: {reference}"


def test_internal_page_links_and_fragments_exist() -> None:
    parser = _parse_portal()
    ids = set(parser.ids)

    for attrs in parser.by_tag("a"):
        href = attrs.get("href", "")
        if href.startswith("#"):
            assert href[1:] in ids, f"Âncora inexistente: {href}"
        elif not href.startswith(("http://", "https://", "mailto:")):
            target = (PORTAL_DIR / href).resolve()
            assert target.is_file(), f"Link local inexistente: {href}"


def test_external_links_open_with_noopener_and_noreferrer() -> None:
    parser = _parse_portal()
    external_links = [
        attrs
        for attrs in parser.by_tag("a")
        if attrs.get("href", "").startswith(("http://", "https://"))
    ]

    assert external_links
    for attrs in external_links:
        assert attrs.get("target") == "_blank", (
            f"Link externo sem target=_blank: {attrs.get('href')}"
        )
        rel_tokens = set(attrs.get("rel", "").split())
        assert {"noopener", "noreferrer"} <= rel_tokens, (
            f"Link externo sem rel seguro: {attrs.get('href')}"
        )


def test_csp_compatible_markup_has_no_inline_scripts_styles_or_handlers() -> None:
    parser = _parse_portal()

    for tag, attrs in parser.tags:
        if tag == "script":
            assert attrs.get("src"), "Script inline não é permitido pela CSP do portal."
        assert "style" not in attrs, f"Atributo style inline encontrado em <{tag}>."
        inline_handlers = [name for name in attrs if name.startswith("on")]
        assert not inline_handlers, f"Handler inline encontrado em <{tag}>: {inline_handlers}"


def test_portal_has_no_forms_or_secrets() -> None:
    parser = _parse_portal()
    html = INDEX_PATH.read_text(encoding="utf-8")

    assert not parser.by_tag("form")
    assert not parser.by_tag("input")
    lowered = html.lower()
    assert 'type="password"' not in lowered
    assert "troque-esta" not in lowered
    assert "jupyter_token=" not in lowered
    assert "datalab_db_password=" not in lowered
    # A página orienta que as credenciais ficam no .env, mas não contém valores.
    assert ".env" in html


def test_nginx_config_has_security_headers_and_no_proxy_to_admin_services() -> None:
    config = NGINX_CONF_PATH.read_text(encoding="utf-8")

    assert "server_tokens off;" in config
    assert "X-Content-Type-Options" in config
    assert "X-Frame-Options" in config
    assert "Referrer-Policy" in config
    assert "Content-Security-Policy" in config
    assert "try_files $uri $uri/ =404;" in config
    assert "proxy_pass" not in config
    assert "listen 80;" in config


def test_compose_defines_portal_on_loopback() -> None:
    compose = COMPOSE_PATH.read_text(encoding="utf-8")

    assert re.search(r"^\s{2}portal:\s*$", compose, flags=re.MULTILINE)
    assert "nginx:1.30.9-alpine" in compose
    assert '"127.0.0.1:${PORTAL_PORT:-8000}:80"' in compose
    assert "./portal:/usr/share/nginx/html:ro" in compose
    assert "./infrastructure/portal/nginx.conf:/etc/nginx/conf.d/default.conf:ro" in compose


def test_javascript_does_not_make_network_requests() -> None:
    script = (PORTAL_DIR / "assets" / "js" / "main.js").read_text(encoding="utf-8")

    assert "fetch(" not in script
    assert "XMLHttpRequest" not in script
    assert "http://" not in script
    assert "https://" not in script
    assert "clipboard" in script


def test_svg_assets_are_valid_xml_without_external_references() -> None:
    svg_files = sorted((PORTAL_DIR / "assets" / "img").glob("*.svg"))
    assert len(svg_files) >= 7

    for svg_path in svg_files:
        root = ET.parse(svg_path).getroot()  # type: ignore[attr-defined]
        assert root.tag.endswith("svg"), f"SVG inválido: {svg_path.name}"
        content = svg_path.read_text(encoding="utf-8")
        assert "http://www.w3.org/2000/svg" in content
        # O único namespace permitido é o do próprio SVG; não deve haver assets remotos.
        sanitized = content.replace("http://www.w3.org/2000/svg", "")
        assert "http://" not in sanitized, f"Referência externa em {svg_path.name}"
        assert "https://" not in sanitized, f"Referência externa em {svg_path.name}"


def test_html_declares_language_and_meta_viewport() -> None:
    parser = _parse_portal()
    viewport = [
        attrs.get("content", "")
        for attrs in parser.by_tag("meta")
        if attrs.get("name") == "viewport"
    ]
    assert viewport and "width=device-width" in viewport[0]
    any_attrs: dict[str, Any] = next(attrs for tag, attrs in parser.tags if tag == "html")
    assert any_attrs["lang"] == "pt-BR"
