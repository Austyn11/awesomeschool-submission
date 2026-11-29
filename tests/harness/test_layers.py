"""앱의 층(AGENTS.md "핵심 원칙"). import는 .importlinter가, 외래 키는 여기서 본다."""

import sys
from pathlib import Path

from django.apps import apps

from tests.harness.conftest import APP_NAMES, REPO_ROOT, read_layers, run


def relation_violations(edges, layers: list[set[str]]) -> list[tuple[str, str]]:
    """아래층이 아닌 앱을 가리키는 관계. 같은 앱은 된다. 같은 층의 다른 앱은 안 된다."""
    depth = {app: index for index, layer in enumerate(layers) for app in layer}
    return sorted(
        {
            (source, target)
            for source, target in edges
            if source != target and depth[target] <= depth[source]
        }
    )


def model_relations() -> set[tuple[str, str]]:
    """우리 앱의 모델이 선언한 관계 필드를 (선언한 앱, 가리키는 앱)으로."""
    edges = set()
    for model in apps.get_models():
        source = model._meta.app_label
        if source not in APP_NAMES:
            continue
        for field in model._meta.get_fields():
            if field.is_relation and not field.auto_created and field.related_model:
                edges.add((source, field.related_model._meta.app_label))
    return edges


def test_importlinter_layers_cover_all_apps_once():
    names = [app for layer in read_layers() for app in layer]
    assert sorted(names) == sorted(APP_NAMES)


def test_importlinter_layers_are_in_documented_order():
    assert read_layers() == [
        {"demo"},
        {"portal", "backoffice"},
        {"exports"},
        {"applications"},
        {"courses", "notifications"},
        {"accounts"},
        {"common"},
    ]


def test_importlinter_contract_passes():
    result = run([Path(sys.executable).parent / "lint-imports"], cwd=REPO_ROOT)
    assert result.returncode == 0, result.stdout


def test_foreign_keys_point_to_same_or_lower_layer():
    edges = model_relations()
    assert ("applications", "courses") in edges
    assert relation_violations(edges, read_layers()) == []


def test_foreign_key_check_detects_upward_and_sideways_edges():
    edges = {
        ("courses", "applications"),
        ("portal", "backoffice"),
        ("applications", "courses"),
        ("exports", "exports"),
    }
    assert relation_violations(edges, read_layers()) == [
        ("courses", "applications"),
        ("portal", "backoffice"),
    ]
