import math
from pydantic import BaseModel, Field


class BeamInput(BaseModel):
    span_m: float = Field(..., gt=0, description="Effective beam span in meters")
    width_mm: float = Field(..., gt=0, description="Beam width b in mm")
    depth_mm: float = Field(..., gt=0, description="Overall beam depth h in mm")
    cover_mm: float = Field(30.0, gt=0, description="Nominal concrete cover in mm")
    link_dia_mm: float = Field(10.0, gt=0, description="Shear link diameter in mm")
    main_bar_dia_mm: float = Field(20.0, gt=0, description="Assumed tension bar diameter in mm")
    gk_kn_m: float = Field(..., ge=0, description="Characteristic permanent load in kN/m")
    qk_kn_m: float = Field(..., ge=0, description="Characteristic variable load in kN/m")
    fck_mpa: float = Field(30.0, gt=0, description="Characteristic cylinder strength fck in MPa")
    fyk_mpa: float = Field(500.0, gt=0, description="Characteristic steel yield strength fyk in MPa")
    alpha_cc: float = Field(0.85, gt=0, le=1.0, description="Coefficient for long-term effects (0.85 in UK/MY NA, 1.0 in EN)")


class BeamDesignResult(BaseModel):
    w_ed_kn_m: float
    m_ed_knm: float
    v_ed_kn: float
    d_mm: float
    k: float
    k_bal: float
    doubly_reinforced: bool
    z_mm: float
    as_req_mm2: float
    as_min_mm2: float
    as_max_mm2: float
    as_design_mm2: float
    status: str


def design_simply_supported_beam_ec2(data: BeamInput) -> BeamDesignResult:
    """
    Deterministic ULS flexural design for a simply supported rectangular RC beam
    carrying UDL according to EN 1992-1-1 (Eurocode 2).
    """
    # 1. Partial safety factors (EN 1992-1-1 Table 2.1N & EN 1990)
    gamma_g = 1.35
    gamma_q = 1.50
    gamma_c = 1.50
    gamma_s = 1.15

    # 2. Design actions (ULS)
    w_ed = gamma_g * data.gk_kn_m + gamma_q * data.qk_kn_m
    m_ed = (w_ed * (data.span_m ** 2)) / 8.0
    v_ed = (w_ed * data.span_m) / 2.0

    # 3. Effective depth d (mm)
    d = data.depth_mm - data.cover_mm - data.link_dia_mm - (data.main_bar_dia_mm / 2.0)
    if d <= 0:
        raise ValueError("Effective depth d must be positive. Increase depth_mm.")

    # 4. Flexural design (EN 1992-1-1 Cl. 6.1, fck <= 50 MPa)
    m_ed_nmm = m_ed * 1e6
    k = m_ed_nmm / (data.width_mm * (d ** 2) * data.fck_mpa)
    k_bal = 0.167  # Balanced K' for zero redistribution

    doubly_reinforced = k > k_bal
    k_eff = min(k, k_bal)

    # Lever arm z (capped at 0.95d)
    z = d * (0.5 + math.sqrt(max(0.0, 0.25 - (k_eff / 1.134))))
    z = min(z, 0.95 * d)

    fyd = data.fyk_mpa / gamma_s
    as_req = m_ed_nmm / (fyd * z)

    # 5. Minimum and maximum longitudinal reinforcement (EN 1992-1-1 Cl. 9.2.1.1)
    fctm = 0.30 * (data.fck_mpa ** (2.0 / 3.0))
    as_min = max(0.26 * (fctm / data.fyk_mpa) * data.width_mm * d, 0.0013 * data.width_mm * d)
    as_max = 0.04 * data.width_mm * data.depth_mm

    as_design = max(as_req, as_min)

    if doubly_reinforced:
        status = "FAIL/WARNING: Compression reinforcement required (K > 0.167) - deepen section."
    elif as_design > as_max:
        status = "FAIL: Required steel exceeds 0.04*Ac maximum limit."
    else:
        status = "PASS: Singly reinforced section satisfies EC2 flexure limits."

    return BeamDesignResult(
        w_ed_kn_m=round(w_ed, 2),
        m_ed_knm=round(m_ed, 2),
        v_ed_kn=round(v_ed, 2),
        d_mm=round(d, 1),
        k=round(k, 4),
        k_bal=k_bal,
        doubly_reinforced=doubly_reinforced,
        z_mm=round(z, 1),
        as_req_mm2=round(as_req, 1),
        as_min_mm2=round(as_min, 1),
        as_max_mm2=round(as_max, 1),
        as_design_mm2=round(as_design, 1),
        status=status,
    )

