"""
Unit tests for store.no_process_chunk_types() - the effective skip set of a processing run.

The helper decides which chunk types are copied through without a language-model call:
'image' and 'pre' always, 'table' only when config.cfg.translate_tables is disabled.
Run with:  python -m pytest tests/test_translation_scope.py -v
"""

import sys
from pathlib import Path

# Ensure project root is on sys.path so imports work from the tests/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from store import NO_PROCESS_CHUNK_TYPES, Translation, no_process_chunk_types


# ===========================================================================
# 1. Table translation gate
# ===========================================================================

class TestTableTranslationGate:
    def test_table_is_skipped_when_translate_tables_is_off(self, monkeypatch):
        monkeypatch.setattr(config.cfg, 'translate_tables', False)
        assert no_process_chunk_types(Translation('orig')) == ['image', 'pre', 'table']

    def test_table_is_processed_when_translate_tables_is_on(self, monkeypatch):
        monkeypatch.setattr(config.cfg, 'translate_tables', True)
        assert no_process_chunk_types(Translation('orig')) == ['image', 'pre']

    def test_code_chunks_are_skipped_in_both_states(self, monkeypatch):
        for toggle in (False, True):
            monkeypatch.setattr(config.cfg, 'translate_tables', toggle)
            skip_types = no_process_chunk_types(Translation('orig'))
            assert 'pre' in skip_types
            assert 'image' in skip_types

    def test_missing_toggle_attribute_defaults_to_disabled(self, monkeypatch):
        """An older state file without translate_tables must not raise."""
        monkeypatch.delattr(config.cfg, 'translate_tables', raising=False)
        assert 'table' in no_process_chunk_types(Translation('orig'))

    def test_table_is_not_added_twice(self, monkeypatch):
        monkeypatch.setattr(config.cfg, 'translate_tables', False)
        translation = Translation('orig')
        translation.chunk_type_no_process = ['image', 'table']
        assert no_process_chunk_types(translation) == ['image', 'table']


# ===========================================================================
# 2. Base types come from the translation / fall back to the constant
# ===========================================================================

class TestBaseChunkTypes:
    def test_base_types_of_the_translation_are_used(self, monkeypatch):
        monkeypatch.setattr(config.cfg, 'translate_tables', False)
        translation = Translation('orig')
        translation.chunk_type_no_process = ['image', 'pre', 'raw']
        assert no_process_chunk_types(translation) == ['image', 'pre', 'raw', 'table']

    def test_falls_back_to_default_when_translation_has_no_base_types(self, monkeypatch):
        monkeypatch.setattr(config.cfg, 'translate_tables', True)
        assert no_process_chunk_types(object()) == list(NO_PROCESS_CHUNK_TYPES)

    def test_helper_does_not_mutate_the_translation(self, monkeypatch):
        monkeypatch.setattr(config.cfg, 'translate_tables', False)
        translation = Translation('orig')
        no_process_chunk_types(translation)
        assert translation.chunk_type_no_process == ['image', 'pre']


# ===========================================================================
# 3. Stored type lists on a Translation
# ===========================================================================

class TestTranslationChunkTypeLists:
    def test_default_no_process_types(self):
        assert Translation('orig').chunk_type_no_process == ['image', 'pre']

    def test_dead_no_translate_attribute_removed(self):
        assert not hasattr(Translation('orig'), 'chunk_type_no_translate')
