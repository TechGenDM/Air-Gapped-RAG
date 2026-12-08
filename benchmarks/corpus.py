"""Deterministic synthetic contract corpora used by the demo and benchmarks.

Every document in this module is generated from code with fixed text, fonts and
page geometry. No confidential data is used, and repeated generation on the same
PyMuPDF version produces byte-identical PDFs.

The module is the single source of truth for synthetic contract text so the demo
and the benchmark corpus cannot drift apart.
"""

from __future__ import annotations

import pymupdf

# Bump when the benchmark contract text or layout changes in a way that
# invalidates previously recorded results.
BENCHMARK_CORPUS_VERSION = "1.0.0"

BENCHMARK_DOCUMENT_FILENAME = "Synthetic_MSA_2026_Benchmark.pdf"
BENCHMARK_DOCUMENT_PAGES = 6


def generate_demo_contract_pdf() -> bytes:
    """Generate the 3-page synthetic Master Services Agreement used by the demo.

    This layout is intentionally frozen: ``scripts/demo_air_gapped_rag.py``
    asserts specific values on specific physical pages.
    """
    doc = pymupdf.open()

    # --- Page 1: Engagement, Scope & Payment Schedule ---
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((50, 60), "MASTER SERVICES AGREEMENT", fontsize=16, fontname="helv")
    p1.insert_text((50, 85), "Document Identifier: MSA-2026-SYNTH-001", fontsize=9, fontname="helv")
    p1.insert_text(
        (50, 115),
        "This Master Services Agreement ('Agreement') is entered into as of October 1, 2026,\n"
        "by and between Meridian Dynamics Corp ('Client') and Nexus Robotics LLC ('Contractor').",
        fontsize=10,
        fontname="helv",
    )
    p1.insert_text((50, 160), "1. SCOPE OF SERVICES", fontsize=12, fontname="helv")
    p1.insert_text(
        (50, 180),
        "Contractor agrees to design, manufacture, and deliver autonomous industrial inspection units\n"
        "as specified in Exhibit A. All deliverables must satisfy ISO-9001 quality criteria.",
        fontsize=10,
        fontname="helv",
    )
    p1.insert_text((50, 230), "2. PAYMENT TERMS AND SCHEDULE", fontsize=12, fontname="helv")
    p1.insert_text(
        (50, 250),
        "Total contract consideration is $850,000 USD payable across milestone deliverables:\n"
        "- Milestone 1 (Design Approval): $250,000 payable net 30 days from sign-off.\n"
        "- Milestone 2 (Prototype Validation): $350,000 payable net 30 days from laboratory test.\n"
        "- Milestone 3 (Final Site Deployment): $250,000 payable net 45 days from commissioning.",
        fontsize=10,
        fontname="helv",
    )
    p1.insert_text((50, 340), "3. PERFORMANCE EVALUATION TIERS", fontsize=12, fontname="helv")
    p1.insert_text(
        (50, 360),
        "Deliverables are audited using the standard quality rating matrix:\n"
        "Tier A: Exceptional (Grade Point 10) - 100% test pass rate with zero defect log.\n"
        "Tier B: Above Standard (Grade Point 8) - Minor cosmetic variance remediated within 48h.\n"
        "Tier C: Standard Acceptable (Grade Point 6) - Functional adherence under standard tolerances.\n"
        "Tier D: Unsatisfactory (Grade Point 2) - Mandatory re-engineering at Contractor expense.",
        fontsize=10,
        fontname="helv",
    )

    # --- Page 2: Liability, Indemnification & Confidentiality ---
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((50, 60), "4. LIMITATION OF LIABILITY & INDEMNIFICATION", fontsize=12, fontname="helv")
    p2.insert_text(
        (50, 85),
        "Except for gross negligence or willful misconduct, neither party shall be liable for indirect,\n"
        "incidental, special, or consequential damages. Under Section 4.2, the aggregate liability cap\n"
        "of Contractor under this Agreement is strictly limited to $250,000 USD or the total fees paid\n"
        "by Client in the preceding twelve (12) months, whichever amount is lesser.",
        fontsize=10,
        fontname="helv",
    )
    p2.insert_text((50, 165), "5. CONFIDENTIALITY AND NON-DISCLOSURE", fontsize=12, fontname="helv")
    p2.insert_text(
        (50, 190),
        "Each party agrees to maintain in confidence all proprietary and technical information disclosed.\n"
        "Under Section 5.3, the confidentiality obligations shall survive termination and remain binding\n"
        "for a duration of three (3) years following the Effective Date of this Agreement.",
        fontsize=10,
        fontname="helv",
    )
    p2.insert_text((50, 270), "6. INTELLECTUAL PROPERTY RIGHTS", fontsize=12, fontname="helv")
    p2.insert_text(
        (50, 295),
        "All custom software and CAD schematics developed specifically for Client constitute work made\n"
        "for hire and belong exclusively to Client upon receipt of full milestone payment.",
        fontsize=10,
        fontname="helv",
    )

    # --- Page 3: Governing Law, Dispute Resolution & Signatures ---
    p3 = doc.new_page(width=595, height=842)
    p3.insert_text((50, 60), "7. GOVERNING LAW AND JURISDICTION", fontsize=12, fontname="helv")
    p3.insert_text(
        (50, 85),
        "This Agreement and all disputes arising hereunder shall be construed and governed in accordance\n"
        "with the laws of the State of Delaware, without regard to conflict of law principles.\n"
        "The parties submit to the exclusive jurisdiction of the state and federal courts in New Castle County.",
        fontsize=10,
        fontname="helv",
    )
    p3.insert_text((50, 160), "8. DISPUTE RESOLUTION AND ARBITRATION", fontsize=12, fontname="helv")
    p3.insert_text(
        (50, 185),
        "Any unresolved claim shall be submitted to confidential, binding commercial arbitration\n"
        "conducted in Wilmington, Delaware, under the rules of the American Arbitration Association (AAA).",
        fontsize=10,
        fontname="helv",
    )
    p3.insert_text((50, 260), "9. EXECUTION AND SIGNATURES", fontsize=12, fontname="helv")
    p3.insert_text(
        (50, 285),
        "IN WITNESS WHEREOF, the authorized representatives of the parties have executed this Agreement:\n\n"
        "For Meridian Dynamics Corp:                     For Nexus Robotics LLC:\n"
        "Signature: [Signed / Eleanor Vance]            Signature: [Signed / Marcus Thorne]\n"
        "Title: Chief Executive Officer                 Title: Managing Director\n"
        "Date: October 1, 2026                          Date: October 1, 2026",
        fontsize=10,
        fontname="helv",
    )

    pdf_bytes = doc.tobytes(no_new_id=True)
    doc.close()
    return pdf_bytes


class _PageWriter:
    """Small deterministic text layout helper for synthetic contracts."""

    def __init__(self, page: pymupdf.Page, y: float = 60, x: float = 50) -> None:
        self.page = page
        self.x = x
        self.y = y

    def heading(self, text: str, gap: float = 8) -> None:
        self.page.insert_text((self.x, self.y), text, fontsize=12, fontname="helv")
        self.y += 22 + gap

    def body(self, text: str, fontsize: float = 10, gap: float = 12) -> None:
        self.page.insert_text((self.x, self.y), text, fontsize=fontsize, fontname="helv")
        line_count = text.count("\n") + 1
        self.y += line_count * fontsize * 1.45 + gap


def generate_benchmark_contract_pdf() -> bytes:
    """Generate the 6-page synthetic benchmark contract.

    The contract is longer than the demo document so retrieval has to
    discriminate between clauses spread over several physical pages. Values are
    intentionally unambiguous and appear on known pages (see
    ``benchmarks/questions.json``).
    """
    doc = pymupdf.open()

    # --- Page 1: Parties, scope, term ---
    w = _PageWriter(doc.new_page(width=595, height=842))
    w.page.insert_text((50, 60), "MASTER SERVICES AGREEMENT", fontsize=16, fontname="helv")
    w.y = 88
    w.body(
        "Document Identifier: MSA-2026-BENCH-002\n"
        "Effective Date: October 1, 2026",
        fontsize=9,
        gap=16,
    )
    w.body(
        "This Master Services Agreement ('Agreement') is entered into as of the Effective Date\n"
        "by and between Meridian Dynamics Corp ('Client'), a Delaware corporation, and\n"
        "Nexus Robotics LLC ('Contractor'), a Michigan limited liability company.",
        gap=16,
    )
    w.heading("1. SCOPE OF SERVICES")
    w.body(
        "Contractor agrees to design, manufacture, and deliver autonomous industrial inspection\n"
        "units as specified in Exhibit A. All deliverables must satisfy ISO-9001 quality criteria\n"
        "and pass the acceptance testing procedure described in Section 4.",
        gap=16,
    )
    w.heading("2. TERM AND RENEWAL")
    w.body(
        "2.1 The initial term of this Agreement is twenty-four (24) months from the Effective Date.\n"
        "2.2 The Agreement renews automatically for successive twelve (12) month periods unless\n"
        "either party provides written notice of non-renewal at least sixty (60) days before the\n"
        "end of the then-current term.\n"
        "2.3 Either party may terminate for material breach after thirty (30) days written notice\n"
        "and a failure to cure the breach within that period.",
        gap=16,
    )

    # --- Page 2: Payment and performance tiers ---
    w = _PageWriter(doc.new_page(width=595, height=842))
    w.heading("3. PAYMENT TERMS AND SCHEDULE")
    w.body(
        "3.1 Total contract consideration is $850,000 USD payable across three milestones:\n"
        "- Milestone 1 (Design Approval): $250,000 payable net 30 days from sign-off.\n"
        "- Milestone 2 (Prototype Validation): $350,000 payable net 30 days from laboratory test.\n"
        "- Milestone 3 (Final Site Deployment): $250,000 payable net 45 days from commissioning.\n"
        "3.2 Late payments accrue interest at 1.5% per month or the maximum rate permitted by law.\n"
        "3.3 All invoices must reference the applicable purchase order number.",
        gap=16,
    )
    w.heading("4. PERFORMANCE EVALUATION TIERS")
    w.body(
        "Deliverables are audited using the standard quality rating matrix:\n"
        "Tier A: Exceptional (Grade Point 10) - 100% test pass rate with zero defect log.\n"
        "Tier B: Above Standard (Grade Point 8) - Minor cosmetic variance remediated within 48h.\n"
        "Tier C: Standard Acceptable (Grade Point 6) - Functional adherence under standard tolerances.\n"
        "Tier D: Unsatisfactory (Grade Point 2) - Mandatory re-engineering at Contractor expense.",
        gap=16,
    )

    # --- Page 3: Liability and indemnification ---
    w = _PageWriter(doc.new_page(width=595, height=842))
    w.heading("5. LIMITATION OF LIABILITY")
    w.body(
        "5.1 Except for gross negligence or willful misconduct, neither party shall be liable for\n"
        "indirect, incidental, special, or consequential damages.\n"
        "5.2 The aggregate liability cap of Contractor under this Agreement is strictly limited to\n"
        "$250,000 USD or the total fees paid by Client in the preceding twelve (12) months,\n"
        "whichever amount is lesser.\n"
        "5.3 The cap in Section 5.2 does not apply to a breach of confidentiality under Section 7.",
        gap=16,
    )
    w.heading("6. INDEMNIFICATION")
    w.body(
        "6.1 Contractor shall indemnify Client against third-party claims arising from bodily injury,\n"
        "property damage, or infringement of intellectual property caused by the deliverables.\n"
        "6.2 Client shall indemnify Contractor against claims arising from Client-provided materials\n"
        "or from Client's use of the deliverables in violation of applicable law.",
        gap=16,
    )

    # --- Page 4: Confidentiality and intellectual property ---
    w = _PageWriter(doc.new_page(width=595, height=842))
    w.heading("7. CONFIDENTIALITY AND NON-DISCLOSURE")
    w.body(
        "7.1 Each party agrees to maintain in confidence all proprietary and technical information\n"
        "disclosed by the other party in connection with this Agreement.\n"
        "7.2 Confidential information excludes information that is publicly available, independently\n"
        "developed, or lawfully received from a third party without restriction.\n"
        "7.3 The confidentiality obligations survive termination and remain binding for three (3) years\n"
        "following the Effective Date.\n"
        "7.4 Confidential information must be protected using at least reasonable administrative,\n"
        "technical, and physical safeguards.",
        gap=16,
    )
    w.heading("8. INTELLECTUAL PROPERTY RIGHTS")
    w.body(
        "8.1 All custom software and CAD schematics developed specifically for Client constitute\n"
        "work made for hire and belong exclusively to Client upon receipt of full milestone payment.\n"
        "8.2 Contractor retains ownership of pre-existing tools, libraries, and know-how.\n"
        "8.3 Contractor grants Client a perpetual, non-exclusive license to use pre-existing tools\n"
        "embedded in the deliverables.",
        gap=16,
    )

    # --- Page 5: Governing law, arbitration, notices ---
    w = _PageWriter(doc.new_page(width=595, height=842))
    w.heading("9. GOVERNING LAW AND JURISDICTION")
    w.body(
        "This Agreement and all disputes arising hereunder shall be construed and governed in\n"
        "accordance with the laws of the State of Delaware, without regard to conflict of law\n"
        "principles. The parties submit to the exclusive jurisdiction of the state and federal\n"
        "courts located in New Castle County, Delaware.",
        gap=16,
    )
    w.heading("10. DISPUTE RESOLUTION AND ARBITRATION")
    w.body(
        "Any unresolved claim shall be submitted to confidential, binding commercial arbitration\n"
        "conducted in Wilmington, Delaware, under the rules of the American Arbitration\n"
        "Association (AAA). The arbitration award shall be final and enforceable.",
        gap=16,
    )
    w.heading("11. NOTICES")
    w.body(
        "All formal notices must be delivered in writing to the addresses below and are deemed\n"
        "received five (5) business days after deposit with a nationally recognized courier.\n"
        "Client Notice Address: 400 Meridian Plaza, Wilmington, Delaware 19801.\n"
        "Contractor Notice Address: 1200 Nexus Parkway, Ann Arbor, Michigan 48104.",
        gap=16,
    )

    # --- Page 6: Insurance, assignment, entire agreement, signatures ---
    w = _PageWriter(doc.new_page(width=595, height=842))
    w.heading("12. INSURANCE")
    w.body(
        "12.1 Contractor shall maintain commercial general liability insurance of at least\n"
        "$2,000,000 per occurrence.\n"
        "12.2 Contractor shall maintain cybersecurity and professional liability insurance of at\n"
        "least $5,000,000 per claim during the term of this Agreement.",
        gap=16,
    )
    w.heading("13. ASSIGNMENT")
    w.body(
        "Neither party may assign this Agreement without the prior written consent of the other\n"
        "party, except to a successor in connection with a merger or sale of substantially all assets.",
        gap=16,
    )
    w.heading("14. ENTIRE AGREEMENT")
    w.body(
        "This Agreement, together with its Exhibits, constitutes the entire agreement between the\n"
        "parties and supersedes all prior negotiations and understandings.",
        gap=16,
    )
    w.body(
        "IN WITNESS WHEREOF, the authorized representatives of the parties have executed this\n"
        "Agreement as of the Effective Date.\n\n"
        "For Meridian Dynamics Corp:                     For Nexus Robotics LLC:\n"
        "Signature: [Signed / Eleanor Vance]            Signature: [Signed / Marcus Thorne]\n"
        "Title: Chief Executive Officer                 Title: Managing Director\n"
        "Date: October 1, 2026                          Date: October 1, 2026",
        gap=12,
    )

    pdf_bytes = doc.tobytes(no_new_id=True)
    doc.close()
    return pdf_bytes


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Write synthetic benchmark PDFs to disk.")
    parser.add_argument("--out", type=Path, default=Path("benchmarks/corpus"), help="Output directory")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "Synthetic_MSA_2026_Demo.pdf").write_bytes(generate_demo_contract_pdf())
    (args.out / BENCHMARK_DOCUMENT_FILENAME).write_bytes(generate_benchmark_contract_pdf())
    print(f"Wrote synthetic corpora to {args.out}")
