from pathlib import Path

import pytest

import evaluate


def test_parse_arguments_defaults_to_results_v3():
    args = evaluate.parse_arguments([])

    assert args.output == Path(
        "evaluation/results-v3.json"
    )
    assert args.force is False


def test_frozen_v2_baseline_cannot_be_overwritten(
    tmp_path,
):
    baseline = (
        tmp_path
        / "evaluation"
        / "results-v2.json"
    )
    baseline.parent.mkdir(parents=True)
    baseline.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="冻结基线"):
        evaluate.prepare_output_path(
            "evaluation/results-v2.json",
            force=True,
            project_root=tmp_path,
        )


def test_existing_output_requires_force(tmp_path):
    output = (
        tmp_path
        / "evaluation"
        / "results-v3.json"
    )
    output.parent.mkdir(parents=True)
    output.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="输出文件已存在"):
        evaluate.prepare_output_path(
            "evaluation/results-v3.json",
            project_root=tmp_path,
        )


def test_force_allows_existing_non_baseline_output(
    tmp_path,
):
    output = (
        tmp_path
        / "evaluation"
        / "results-v3.json"
    )
    output.parent.mkdir(parents=True)
    output.write_text("{}", encoding="utf-8")

    result = evaluate.prepare_output_path(
        "evaluation/results-v3.json",
        force=True,
        project_root=tmp_path,
    )

    assert result == output.resolve()