"""개별 감정평가서 실행 예제."""

from src import config
from src.runs.clients import document_models

from .parser import AppraisalParser


def main() -> None:
    sections, extraction = document_models(use_responses_api=True)
    parser = AppraisalParser(section_llm=sections, extraction_llm=extraction)
    result = parser.invoke(
        source_path=config.EXAMPLE_APPRAISAL,
        output_root=config.EXAMPLE_OUTPUT / "appraisal",
    )

    print(f"split_dir={result.split_dir}")
    print(f"land_building_pdf={result.land_building_pdf}")
    print(f"machinery_pdf={result.machinery_pdf}")
    print(f"json_path={result.json_path}")
    print(f"land_groups={len(result.data.land)}")
    print(f"building_groups={len(result.data.building)}")
    print(f"machinery_items={len(result.data.machinery)}")


if __name__ == "__main__":
    main()
