from typing import Literal, Optional

from pydantic import BaseModel, Field

Pillar = Literal["Konektivitas", "Kompetensi", "Kapasitas"]
Window = Literal["0-6 bulan", "6-18 bulan", "18-36 bulan"]


class ScenarioIn(BaseModel):
    ump_pct: float = Field(0, ge=0, le=30)
    rls: float = Field(0, ge=0, le=3)
    ipm: float = Field(0, ge=0, le=5)
    tpak: float = Field(0, ge=-5, le=10)


class SimulateIn(ScenarioIn):
    provinsi: str = Field(min_length=2, max_length=60)


class MobilityIn(BaseModel):
    asal: str = Field(min_length=2, max_length=60)
    pendidikan: Literal["sma", "dip", "s1"]


class BriefIn(BaseModel):
    provinsi: str = Field(min_length=2, max_length=60)
    skenario: Optional[ScenarioIn] = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatIn(BaseModel):
    provinsi: str = Field(min_length=2, max_length=60)
    pesan: list[ChatMessage] = Field(min_length=1, max_length=40)
    skenario: Optional[ScenarioIn] = None


class Evidence(BaseModel):
    indikator: str = Field(description="Indicator name, e.g. TPT")
    nilai: str = Field(description="Value copied from the payload, with unit")
    pembanding: str = Field(description="Comparison value copied from the payload, with unit")


class Diagnosis(BaseModel):
    tipe: str = Field(description="Problem type, copied from tipe_masalah_aturan unless the data clearly contradicts it")
    penjelasan: str
    bukti_data: list[Evidence] = Field(min_length=2, max_length=4)


class Action(BaseModel):
    pilar: Pillar
    aksi: str
    pelaksana: str = Field(description="Agencies chosen only from the allowed list")
    jangka_waktu: Window
    sumber_pendanaan: str
    risiko: str
    indikator_pemantauan: str
    dasar_data: str = Field(description="Payload field name and value that justify the action")


class Swot(BaseModel):
    kekuatan: list[str] = Field(min_length=1, max_length=4)
    kelemahan: list[str] = Field(min_length=1, max_length=4)
    peluang: list[str] = Field(min_length=1, max_length=4)
    ancaman: list[str] = Field(min_length=1, max_length=4)


class Warning(BaseModel):
    level: Literal["KUNING", "MERAH"]
    pesan: str
    pemicu: str


class PolicyBrief(BaseModel):
    ringkasan_eksekutif: str
    diagnosis: Diagnosis
    matriks_3k: list[Action] = Field(min_length=3, max_length=9)
    swot: Swot
    peringatan_dini: list[Warning] = Field(max_length=4)
    catatan_keterbatasan: str


class PdfIn(BaseModel):
    provinsi: str = Field(min_length=2, max_length=60)
    brief: PolicyBrief
    sumber: Literal["ai", "aturan"]
    model: Optional[str] = Field(default=None, max_length=80)
    skenario: Optional[ScenarioIn] = None


class JobRecommendIn(BaseModel):
    asal: str = Field(min_length=2, max_length=60)
    pendidikan: Literal["sma", "dip", "s1"]
    bidang: str = Field(min_length=2, max_length=120)


class JobRoleItem(BaseModel):
    posisi: str = Field(description="Concrete job title suitable for the field and education")
    provinsi_cocok: str = Field(description="Province name chosen from the provided list")
    alasan: str = Field(description="Why this role fits the province profile and user background")
    keterampilan: list[str] = Field(min_length=2, max_length=4)
    kata_kunci: str = Field(description="Short 2-4 word search keyword for job portals")


class JobRecommendOut(BaseModel):
    ringkasan: str
    rekomendasi_posisi: list[JobRoleItem] = Field(min_length=3, max_length=5)
    tips_lamaran: str


class JobChatIn(BaseModel):
    asal: str = Field(min_length=2, max_length=60)
    pendidikan: Literal["sma", "dip", "s1"]
    bidang: str = Field(default="", max_length=120)
    pesan: list[ChatMessage] = Field(min_length=1, max_length=40)
