import json
from pathlib import Path

from regulatory_metadata import extract_metadata

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"


def test_html_fixture_extracts_fields_with_evidence_and_source_url():
    url = "https://www.rbi.org.in/Scripts/FS_Notification.aspx?Id=12848"
    result = extract_metadata(FIXTURES / "rbi_digital_lending.html", url)
    fields = result["fields"]
    assert fields["title"]["value"] == "Reserve Bank of India (Digital Lending) Directions, 2025"
    assert fields["regulator"]["value"] == "Reserve Bank of India"
    assert fields["publication_date"]["value"] == "2025-05-08"
    assert fields["document_type"]["value"] == "Directions"
    assert fields["source_url"]["value"] == url
    assert fields["source_url"]["method"] == "caller-supplied source URL"
    assert all(item["evidence"] is not None for item in fields.values())
    assert result["human_review_required"] is False


def test_missing_fields_are_null_and_routed_for_human_review():
    result = extract_metadata(FIXTURES / "ambiguous_document.html", None)
    fields = result["fields"]
    assert fields["title"]["value"] == "Digital lending update"
    assert fields["regulator"]["value"] is None
    assert fields["publication_date"]["value"] is None
    assert fields["document_type"]["value"] is None
    assert fields["source_url"]["value"] is None
    assert result["human_review_required"] is True
    assert "publication_date is missing" in result["review_reasons"]


def test_pdf_fixture_uses_embedded_title_and_labeled_date():
    result = extract_metadata(FIXTURES / "rbi_guidelines.pdf", "https://www.rbi.org.in/example")
    fields = result["fields"]
    assert fields["title"]["value"] == "RBI Guidelines on Digital Lending"
    assert fields["regulator"]["value"] == "Reserve Bank of India"
    assert fields["publication_date"]["value"] == "2022-09-02"
    assert fields["document_type"]["value"] == "Guidelines"
    assert result["human_review_required"] is False


def test_no_silent_url_invention_and_json_serializable_output():
    result = extract_metadata(FIXTURES / "ambiguous_document.html", None)
    assert result["fields"]["source_url"]["value"] is None
    assert json.loads(json.dumps(result))["human_review_required"] is True
