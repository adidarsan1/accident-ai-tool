"""Pydantic models used both as the Gemini ``response_schema`` and as the
in-app data model.

Note: the Gemini structured-output schema does not accept default values,
so every field is required here. Gemini is instructed to return an empty
string / empty list when a value is not present in the Case Diary.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class CaseType(str, Enum):
    NON_FATAL_SIMPLE = "NON_FATAL_SIMPLE"
    NON_FATAL_GRIEVOUS = "NON_FATAL_GRIEVOUS"
    FATAL = "FATAL"
    UNKNOWN = "UNKNOWN"


class InjuryNature(str, Enum):
    SIMPLE = "Simple"
    GRIEVOUS = "Grievous"
    FATAL = "Fatal"
    NOT_STATED = "Not Stated"


class AccusedDetails(BaseModel):
    name: str = Field(description="Accused full name with initial, in Tamil as in FIR/CD")
    father_or_husband_name: str
    age: str = Field(description="Age in years. Empty string if not in CD")
    gender: str
    address: str
    driving_licence_no: str = Field(description="DL number and validity, or empty string")
    vehicle_no: str = Field(description="Offending vehicle registration number")
    arrest_date: str = Field(description="Date of arrest / station bail, or empty string")
    arrest_details: str = Field(description="Arrest, bail, surety details in Tamil")


class VehicleDetails(BaseModel):
    registration_no: str
    vehicle_type: str
    owner_name_address: str
    driver_name: str
    role: str = Field(description="'Offending' or 'Victim'")
    insurance_details: str
    mvi_findings: str = Field(description="Damages and brake efficiency from Form AIR")


class CaseMetadata(BaseModel):
    crime_no: str = Field(description="Crime number only, e.g. '45'")
    year: str = Field(description="Four digit year of the crime, e.g. '2026'")
    ps_name: str
    district: str
    fir_sections: str = Field(description="Sections as registered in FIR, e.g. '281, 125(a) BNS'")
    altered_sections: str = Field(description="Altered sections if any, else empty string")
    case_type: CaseType
    injury_nature: InjuryNature
    occurrence_date: str
    occurrence_time: str
    place_of_occurrence: str
    fir_date_time: str
    complainant_name: str
    victims: list[str] = Field(description="Injured / deceased persons with age")
    accused: list[AccusedDetails]
    vehicles: list[VehicleDetails]
    mechanical_defect_status: str = Field(
        description="MVI opinion on mechanical defect, e.g. 'No mechanical defect'"
    )
    medical_summary: str = Field(description="AR/WC/PMR numbers, doctor and opinion")
    missing_fields_warnings: list[str] = Field(
        description="Each important field absent from the CD (accused age, arrest date, etc.)"
    )


class WitnessStatement(BaseModel):
    witness_no: str = Field(description="e.g. 'சா.1' / 'PW-1'")
    name_age: str = Field(description="Name, relation, age, e.g. 'ராமு (45), த/பெ. கண்ணன்'")
    role_title: str = Field(description="Role, e.g. 'புகார்தாரர் / காயமடைந்தவர்'")
    meta_line: str = Field(description="Address / place & date of examination line")
    statement_paragraphs: list[str]


class MemoEntry(BaseModel):
    witness_no: str
    name_and_address: str
    facts_to_prove: str


class ChargeSheet(BaseModel):
    sender: str
    recipient: str
    subject: str
    accused_particulars: list[str]
    charge_paragraphs: list[str]
    place: str
    date_placeholder: str


class CaseExtraction(BaseModel):
    case_metadata: CaseMetadata
    statements: list[WitnessStatement]
    memo_of_evidence: list[MemoEntry]
    charge_sheet: ChargeSheet
