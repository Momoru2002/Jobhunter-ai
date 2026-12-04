from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import httpx
import pytest

from jobhunter.core.ports.connector import SearchQuery
from jobhunter.infra.plugins.loader import PluginError, PluginNotTrusted, load_plugin
from jobhunter.infra.plugins.manifest import ManifestError, directory_checksum, load_manifest

EXAMPLE = Path(__file__).parent.parent / "examples" / "plugins" / "jsonfeed"


@pytest.fixture
def plugin_dir(tmp_path) -> Path:
    dest = tmp_path / "jsonfeed"
    shutil.copytree(EXAMPLE, dest)
    return dest


def test_example_manifest_is_valid():
    m = load_manifest(EXAMPLE)
    assert m.id == "example-jsonfeed" and m.kind == "job_source"
    assert m.compliance.access_method == "public_api" and m.compliance.auto_submit is False


def test_untrusted_plugin_is_refused(plugin_dir):
    with pytest.raises(PluginNotTrusted, match="belum disetujui"):
        load_plugin(plugin_dir, trusted={})


def test_trusted_plugin_loads_and_runs_offline(plugin_dir):
    trusted = {"example-jsonfeed": directory_checksum(plugin_dir)}
    feed = [{"id": "1", "title": "Python Dev", "company": "Acme", "url": "https://x.test/1"}]
    loaded = load_plugin(plugin_dir, trusted, {"feed_url": "https://x.test/feed"})
    loaded.instance._transport = httpx.MockTransport(lambda r: httpx.Response(200, json=feed))

    async def go():
        return [x async for x in loaded.instance.discover(SearchQuery())]

    raws = asyncio.run(go())
    job = loaded.instance.normalize(raws[0])
    assert job.title == "Python Dev" and job.source == "example-jsonfeed"


def test_modified_plugin_is_refused_after_trust(plugin_dir):
    trusted = {"example-jsonfeed": directory_checksum(plugin_dir)}
    (plugin_dir / "jsonfeed_connector.py").write_text("# dimodifikasi\n", encoding="utf-8")
    with pytest.raises(PluginNotTrusted, match="berubah"):
        load_plugin(plugin_dir, trusted)


def test_broken_plugin_code_is_contained(plugin_dir):
    (plugin_dir / "jsonfeed_connector.py").write_text("raise RuntimeError('boom')\n", encoding="utf-8")
    trusted = {"example-jsonfeed": directory_checksum(plugin_dir)}
    with pytest.raises(PluginError, match="boom"):
        load_plugin(plugin_dir, trusted)


def test_plugin_must_subclass_connector(plugin_dir):
    (plugin_dir / "jsonfeed_connector.py").write_text("class JsonFeedConnector: pass\n", encoding="utf-8")
    trusted = {"example-jsonfeed": directory_checksum(plugin_dir)}
    with pytest.raises(PluginError, match="JobSourceConnector"):
        load_plugin(plugin_dir, trusted)


def test_manifest_rejects_bad_api_version(plugin_dir):
    p = plugin_dir / "plugin.toml"
    p.write_text(p.read_text().replace('api_version = "1"', 'api_version = "99"'), encoding="utf-8")
    with pytest.raises(ManifestError, match="api_version"):
        load_manifest(plugin_dir)


def test_job_source_requires_compliance_section(plugin_dir):
    p = plugin_dir / "plugin.toml"
    text = p.read_text()
    p.write_text(text.split("[compliance]")[0] + "[permissions]\nnetwork=[]\n", encoding="utf-8")
    with pytest.raises(ManifestError, match="compliance"):
        load_manifest(plugin_dir)


def test_manifest_rejects_unknown_access_method(plugin_dir):
    p = plugin_dir / "plugin.toml"
    p.write_text(p.read_text().replace("public_api", "scrape_everything"), encoding="utf-8")
    with pytest.raises(ManifestError):
        load_manifest(plugin_dir)


def test_missing_manifest(tmp_path):
    with pytest.raises(ManifestError, match="tidak ditemukan"):
        load_manifest(tmp_path)
