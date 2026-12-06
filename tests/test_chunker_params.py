"""
Unit tests for persisting the chunker settings with a book (change: persist-chunker-params).

Covered:
1. `Mainstore` records `chunker_maxp` / `chunker_maxwords` and describes them (`chunker_info`).
2. `store.apply_chunker_params` restores them into `config.cfg`, and leaves the
   configuration alone for stores saved before the settings were recorded.
3. `epubArena3.main` records the settings used for chunking in the saved store.
4. `Publication.genHTML_SideBySide` names the settings in the original column's info row.
Run with:  python -m pytest tests/test_chunker_params.py -v
"""

import pickle
import sys
from pathlib import Path

import pytest

# Ensure project root is on sys.path so imports work from the tests/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # imported first: bootstraps the config <-> prompts import cycle
import store
from errorLog import log
from store import Chunk, Mainstore, Publication


def _legacy_store() -> Mainstore:
    """A store as unpickled from a file written before the settings existed."""
    legacy = Mainstore('old.epub')
    del legacy.chunker_maxp
    del legacy.chunker_maxwords
    return pickle.loads(pickle.dumps(legacy))


@pytest.fixture
def chunker_cfg(monkeypatch):
    """Known configured chunker settings, restored after the test."""
    monkeypatch.setattr(config.cfg, 'chunker_maxp', 20)
    monkeypatch.setattr(config.cfg, 'chunker_maxwords', 350)
    return config.cfg


class TestMainstoreSettings:
    def test_new_store_has_no_settings(self):
        mainstore = Mainstore('book.epub')
        assert mainstore.chunker_maxp is None
        assert mainstore.chunker_maxwords is None

    def test_info_known(self):
        mainstore = Mainstore('book.epub')
        mainstore.chunker_maxp, mainstore.chunker_maxwords = 10, 200
        assert mainstore.chunker_info() == 'chunker: maxp 10 | maxwords 200'

    def test_info_unknown_for_new_and_legacy_store(self):
        assert Mainstore('book.epub').chunker_info() == 'chunker: unknown'
        assert _legacy_store().chunker_info() == 'chunker: unknown'


class TestApplyChunkerParams:
    def test_settings_restored(self, chunker_cfg):
        mainstore = Mainstore('book.epub')
        mainstore.chunker_maxp, mainstore.chunker_maxwords = 10, 200
        store.apply_chunker_params(mainstore)
        assert (chunker_cfg.chunker_maxp, chunker_cfg.chunker_maxwords) == (10, 200)

    def test_store_without_settings_leaves_config(self, chunker_cfg):
        store.apply_chunker_params(Mainstore('book.epub'))
        assert (chunker_cfg.chunker_maxp, chunker_cfg.chunker_maxwords) == (20, 350)

    def test_legacy_store_leaves_config(self, chunker_cfg):
        store.apply_chunker_params(_legacy_store())
        assert (chunker_cfg.chunker_maxp, chunker_cfg.chunker_maxwords) == (20, 350)


class TestRecordedWhenChunking:
    @pytest.fixture
    def run_main(self, monkeypatch, tmp_path, chunker_cfg):
        """Run epubArena3.main on a stubbed book; return a loader for the saved store."""
        import epubArena3  # pylint: disable=import-outside-toplevel

        class StubExtractor:
            def __init__(self, _filename):
                self.chapterhtmlpkg = [Chunk('page.xhtml', 0, 'text', '<p>Hallo Welt.</p>', 0)]
                self.title, self.author, self.language = 'T', 'A', 'de'

            def extract_chapters(self):
                pass

        class StubPublication:
            def __init__(self, _estore):
                self.html_filename = ''

            def __getattr__(self, _name):
                return lambda *args, **kwargs: None

        for name in ('PATH_PKL', 'PATH_OUT', 'PATH_LOG', 'PATH_INP'):
            monkeypatch.setattr(config, name, tmp_path)
        monkeypatch.setattr(epubArena3, 'Extractor', StubExtractor)
        monkeypatch.setattr(epubArena3, 'Publication', StubPublication)
        monkeypatch.setattr(config.cfg, 'publish_only', True)
        monkeypatch.setattr(config.cfg, 'publish_markdown', False)
        monkeypatch.setattr(config.cfg, 'reload_epub', False)
        monkeypatch.setattr(log, 'errorcount', 0)

        def run(maxp: int, maxwords: int, reload_epub: bool = False) -> Mainstore:
            chunker_cfg.chunker_maxp, chunker_cfg.chunker_maxwords = maxp, maxwords
            config.cfg.reload_epub = reload_epub
            epubArena3.main('book.epub')
            return store.loadstore('book.epub')
        return run

    def test_first_chunking_records_settings(self, run_main):
        saved = run_main(10, 200)
        assert (saved.chunker_maxp, saved.chunker_maxwords) == (10, 200)

    def test_reload_replaces_settings(self, run_main):
        run_main(10, 200)
        saved = run_main(10, 350, reload_epub=True)
        assert saved.chunker_maxwords == 350

    def test_no_rechunk_keeps_settings(self, run_main):
        run_main(10, 200)
        saved = run_main(30, 500)  # already chunked, no reload -> settings untouched
        assert (saved.chunker_maxp, saved.chunker_maxwords) == (10, 200)


class TestSideBySideInfo:
    def _info_cell(self, monkeypatch, tmp_path, mainstore: Mainstore) -> str:
        monkeypatch.setattr(config, 'PATH_OUT', tmp_path)
        monkeypatch.setattr(config.cfg, 'use_markdown', False)
        mainstore.source.chunks = [Chunk('page.xhtml', 1, 'text', 'Hallo')]
        mainstore.source.set_finished()
        publication = Publication(mainstore)
        publication.genHTML_SideBySide([mainstore.source])
        markup = (tmp_path / publication.html_filename).read_text(encoding='utf-8')
        row = markup.split('<tr class="inforow">', 1)[1]
        return row.split('</td>', 1)[0]

    def test_settings_known(self, monkeypatch, tmp_path):
        mainstore = Mainstore('book.epub')
        mainstore.chunker_maxp, mainstore.chunker_maxwords = 10, 200
        assert 'chunker: maxp 10 | maxwords 200' in self._info_cell(monkeypatch, tmp_path, mainstore)

    def test_settings_unknown(self, monkeypatch, tmp_path):
        assert 'chunker: unknown' in self._info_cell(monkeypatch, tmp_path, _legacy_store())
