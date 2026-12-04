import pytest

from schemas import (
    AccusedDetails, CaseExtraction, CaseMetadata, CaseType, ChargeSheet,
    InjuryNature, MemoEntry, VehicleDetails, WitnessStatement,
)


def make_extraction(**meta_overrides) -> CaseExtraction:
    meta = dict(
        crime_no="45", year="2026", ps_name="TIW Thanjavur", district="தஞ்சாவூர் மாவட்டம்",
        fir_sections="281, 125(a) BNS", altered_sections="",
        case_type=CaseType.NON_FATAL_GRIEVOUS, injury_nature=InjuryNature.GRIEVOUS,
        occurrence_date="01.03.2026", occurrence_time="18.30", place_of_occurrence="காந்திஜி சாலை",
        fir_date_time="02.03.2026 10.00", complainant_name="ராமு",
        victims=["ராமு (45)"],
        accused=[AccusedDetails(
            name="சுரேஷ்", father_or_husband_name="முருகன்", age="", gender="ஆண்",
            address="தஞ்சாவூர்", driving_licence_no="TN49 2020000123", vehicle_no="TN 49 AB 1234",
            arrest_date="", arrest_details="",
        )],
        vehicles=[VehicleDetails(
            registration_no="TN 49 AB 1234", vehicle_type="Car", owner_name_address="x",
            driver_name="சுரேஷ்", role="Offending", insurance_details="", mvi_findings="",
        )],
        mechanical_defect_status="No mechanical defect", medical_summary="AR 12/2026, Fracture",
        missing_fields_warnings=[],
    )
    meta.update(meta_overrides)
    return CaseExtraction(
        case_metadata=CaseMetadata(**meta),
        statements=[WitnessStatement(
            witness_no="சா.1", name_age="ராமு (வயது 45)", role_title="புகார்தாரர்",
            meta_line="தஞ்சாவூர்", statement_paragraphs=["நான் குடும்பத்துடன் வசித்து வருகிறேன்."],
        )],
        memo_of_evidence=[
            MemoEntry(witness_no="சா.1", name_and_address="ராமு", facts_to_prove="விபத்து குறித்து"),
            MemoEntry(witness_no="சா.2", name_and_address="டாக்டர்", facts_to_prove="காயச் சான்றிதழ்"),
        ],
        charge_sheet=ChargeSheet(
            sender="IO", recipient="JM-III", subject="பொருள்: இறுதி அறிக்கை",
            accused_particulars=["சுரேஷ், த/பெ. முருகன்"], charge_paragraphs=["எதிரி ..."],
            place="தஞ்சாவூர்", date_placeholder="____.____.2026",
        ),
    )


@pytest.fixture
def extraction() -> CaseExtraction:
    return make_extraction()
