from retro_app.plugins.registry import registry


def test_registry_bundle_has_required_plugins():
    bundle = registry.bundle()
    assert bundle.asr is not None
    assert bundle.ocr is not None
    assert bundle.resume_parser is not None
    assert bundle.llm is not None
    assert bundle.qa_structurer is not None
