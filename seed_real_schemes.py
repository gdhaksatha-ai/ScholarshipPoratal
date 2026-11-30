"""20 real scholarship schemes (India + Tamil Nadu).

Facts were researched from official and secondary sources on 29 Nov 2026 (see SOURCES.md).
Scheme amounts, income limits and dates change every year, so every description tells the student
to confirm on the official website. Empty deadline = dates are set by a state portal / not announced.

Run on an existing database:   py seed_real_schemes.py
(adds any missing schemes and switches off the 6 old demo scholarships)
"""
import os
import sqlite3

NOTE = " Details checked on 29 Nov 2026. Confirm amounts and dates on the official website before applying."

NE_STATES = "Arunachal Pradesh,Assam,Manipur,Meghalaya,Mizoram,Nagaland,Sikkim,Tripura"
NSP = "https://scholarships.gov.in"

DEFAULTS = dict(
    scheme_category="", description="", amount=0, start_date=None, deadline="", min_percentage=None,
    max_income=None, max_age=None, categories="", genders="", courses="", eligible_years="", states="",
    disability_only=0, min_disability_percent=None, required_docs="", official_url="", other_conditions="",
    is_active=1,
)

REAL = [
    # ---------------------------------------------------------------- Central
    dict(title="AICTE Pragati Scholarship for Girls", provider="AICTE, Ministry of Education",
         scheme_category="Girl student", amount=50000, start_date="2026-06-01", deadline="2026-11-30",
         description="Rs 50,000 a year for girls in AICTE-approved technical degree or diploma courses, covering tuition, books and equipment. "
                     "NSP shows 30 Nov 2026 as the last date; AICTE's own notice said 31 Oct 2026." + NOTE,
         max_income=800000, genders="Female", courses="Diploma,UG", eligible_years="1st Year,2nd Year (Lateral Entry)",
         required_docs="Aadhaar,Marksheet,Income Certificate,Admission Proof", official_url=NSP,
         other_conditions="Admission in an AICTE-approved institution; maximum two girl children per family"),
    dict(title="AICTE Saksham Scholarship for Specially Abled Students", provider="AICTE, Ministry of Education",
         scheme_category="Disability", amount=50000, start_date="2026-06-01", deadline="2026-11-30",
         description="Rs 50,000 a year for students with 40% or more disability in AICTE-approved technical degree or diploma courses. "
                     "Give your consent on the UDID portal before applying on NSP." + NOTE,
         max_income=800000, courses="Diploma,UG", eligible_years="1st Year,2nd Year (Lateral Entry)",
         disability_only=1, min_disability_percent=40,
         required_docs="UDID Card,Income Certificate,Marksheet,Admission Proof", official_url=NSP,
         other_conditions="Admission in an AICTE-approved institution"),
    dict(title="PM-USP Central Sector Scholarship (CSSS)", provider="Department of Higher Education, Ministry of Education",
         scheme_category="Merit", amount=12000, start_date="2026-06-02", deadline="2026-11-30",
         description="Rs 12,000 a year for UG students (Rs 20,000 for PG and the later years of professional courses). "
                     "Half of the awards are for girls. Fresh applicants must be above the 80th percentile in their Class 12 stream." + NOTE,
         max_income=450000, courses="UG,PG",
         required_docs="Class 12 Marksheet,Income Certificate,Bank Passbook", official_url=NSP,
         other_conditions="Above the 80th percentile in your Class 12 board stream; regular full-time course; no other scholarship"),
    dict(title="PM YASASVI Top Class Education for OBC/EBC/DNT (College)", provider="Ministry of Social Justice and Empowerment",
         scheme_category="OBC", amount=200000, start_date="2026-06-01", deadline="2026-11-30",
         description="Tuition and fees up to Rs 2 lakh a year, plus living expenses, books and a laptop grant, at notified top-class institutions. "
                     "OBC, EBC and DNT students qualify; this portal maps all three to OBC." + NOTE,
         max_income=250000, categories="OBC", courses="UG,PG",
         required_docs="Caste Certificate,Income Certificate,Admission Proof,Bank Passbook", official_url=NSP,
         other_conditions="Admission to a notified top-class institution (IIT, IIM, NIT, AIIMS, NAAC A+/A++ or NIRF top 100); maximum two siblings per family"),
    dict(title="Post Matric Scholarship for Students with Disabilities", provider="Department of Empowerment of Persons with Disabilities",
         scheme_category="Disability", amount=140000, start_date="2026-07-25", deadline="2026-11-30",
         description="Fees up to Rs 1.4 lakh a year plus book, disability and maintenance allowances. The actual amount depends on your course and fees." + NOTE,
         max_income=250000, courses="School,Diploma,UG,PG", disability_only=1, min_disability_percent=40,
         required_docs="UDID Card,Income Certificate,Marksheet,Admission Proof", official_url=NSP,
         other_conditions="School means Class 11-12; maximum two children with disability per parents"),
    dict(title="Top Class Education Scholarship for SC Students", provider="Ministry of Social Justice and Empowerment",
         scheme_category="SC", amount=200000, start_date="2026-06-01", deadline="2026-11-30",
         description="Tuition and non-refundable fees up to Rs 2 lakh a year, plus an academic allowance, at notified top-class institutions." + NOTE,
         max_income=800000, categories="SC", courses="UG,PG",
         required_docs="Caste Certificate,Income Certificate,Admission Proof,Class 12 Marksheet", official_url=NSP,
         other_conditions="Admission to a notified top-class institution (IIT, IIM, NIT, AIIMS, NAAC A+/A++ or NIRF top 100)"),
    dict(title="National Means-cum-Merit Scholarship (NMMSS)", provider="Department of School Education, Ministry of Education",
         scheme_category="Merit-cum-means", amount=12000, start_date="2026-06-01", deadline="2026-11-15",
         description="Rs 12,000 a year (Rs 1,000 a month) for Class 9 to 12 students, about 1 lakh new awards each year. "
                     "The 2026-27 window closed on 15 Nov 2026 after several extensions." + NOTE,
         max_income=350000, courses="School",
         required_docs="Income Certificate,Marksheet,Bank Passbook", official_url=NSP,
         other_conditions="Class 7 marks of 55% (50% for SC/ST) to take the state selection test; study in a government, aided or local-body school"),
    dict(title="ISHAN UDAY Scholarship for North East Students", provider="UGC, Ministry of Education",
         scheme_category="North East", amount=80000, start_date="2026-09-16", deadline="2026-10-31",
         description="Monthly scholarship for first-year UG students from the North Eastern Region. The latest guideline read gives Rs 8,000 a month for 10 months; "
                     "older sources give Rs 5,400 to 7,800, so check the current guideline. The NSP window shown closed on 31 Oct 2026." + NOTE,
         max_income=449999, courses="UG", eligible_years="1st Year", states=NE_STATES,
         required_docs="Domicile Certificate,Income Certificate,Class 12 Marksheet", official_url=NSP,
         other_conditions="Domicile of a North Eastern state and Class 12 passed from a school there; regular full-time course"),
    dict(title="PG Indira Gandhi Scholarship for Single Girl Child", provider="UGC, Ministry of Education",
         scheme_category="Girl student", amount=36200,
         description="Rs 36,200 a year for two years for a single girl child taking a full-time Master's course. "
                     "Based on UGC guidelines; no 2026-27 dates were confirmed." + NOTE,
         max_age=29, genders="Female", courses="PG", eligible_years="1st Year",
         required_docs="Single Girl Child Affidavit,Joining Report,UG Marksheet", official_url=NSP,
         other_conditions="Only child of your parents (twin daughters allowed); under 30 at PG admission; UGC-recognised institution, no distance courses"),
    dict(title="Prime Minister's Scholarship Scheme (PMSS) for Ex-Servicemen Wards", provider="Department of Ex-Servicemen Welfare, Ministry of Defence",
         scheme_category="Ex-servicemen", amount=30000,
         description="Rs 30,000 a year for boys and Rs 36,000 for girls (Rs 2,500 and Rs 3,000 a month) for wards and widows of ex-servicemen "
                     "and ex-Coast Guard personnel in professional courses. No 2026-27 dates were found." + NOTE,
         min_percentage=60, courses="UG,PG", eligible_years="1st Year",
         required_docs="ESM Certificate,Marksheet,Admission Proof,Bank Passbook", official_url="https://desw.gov.in/prime-ministers-scholarship-scheme-pmss",
         other_conditions="Ward or widow of an ex-serviceman or ex-Coast Guard; professional course such as engineering, medicine, MBA or MCA; boys up to age 25; maximum two wards per ex-serviceman"),
    dict(title="Post Matric Scholarship for SC Students", provider="Ministry of Social Justice and Empowerment (run by state governments)",
         scheme_category="SC", amount=0,
         description="Fees plus a maintenance allowance for SC students after Class 10. The amount depends on your course group and whether you live in a hostel. "
                     "Dates differ by state." + NOTE,
         max_income=250000, categories="SC", courses="School,Diploma,UG,PG,PhD",
         required_docs="Caste Certificate,Income Certificate,Marksheet,Fee Receipt", official_url=NSP,
         other_conditions="Apply through your own state's scholarship portal; the income limit may be raised to Rs 4.5 lakh (not confirmed)"),
    dict(title="Post Matric Scholarship for ST Students", provider="Ministry of Tribal Affairs (run by state governments)",
         scheme_category="ST", amount=0,
         description="Compulsory fees plus a monthly maintenance allowance for ST students after Class 10. Rates depend on the course group and hostel status. "
                     "Dates differ by state." + NOTE,
         max_income=250000, categories="ST", courses="School,Diploma,UG,PG,PhD",
         required_docs="Community Certificate,Income Certificate,Marksheet", official_url="https://dbttribal.gov.in/",
         other_conditions="Apply through your own state's scholarship portal"),
    dict(title="National Fellowship and Scholarship for ST Students (Higher Education)", provider="Ministry of Tribal Affairs",
         scheme_category="ST", amount=0, deadline="2026-11-30",
         description="Support for ST students at notified higher-education institutions. NSP shows 30 Nov 2026 as the last date; "
                     "the ministry's letter said 31 Oct 2026." + NOTE,
         max_income=600000, categories="ST", courses="UG,PG,PhD",
         required_docs="Community Certificate,Income Certificate,Admission Proof", official_url=NSP,
         other_conditions="Admission to one of the notified institutions listed in the 2026-27 notice"),

    # ------------------------------------------------------------ Tamil Nadu
    dict(title="Pudhumai Penn Scheme", provider="Government of Tamil Nadu",
         scheme_category="Girl student", amount=12000,
         description="Rs 1,000 a month until the course ends for girls from government schools who go on to college. No income limit. "
                     "Apply through your college." + NOTE,
         genders="Female", courses="Diploma,UG", states="Tamil Nadu",
         required_docs="Aadhaar,Bonafide Certificate,Bank Passbook", official_url="https://pudhumaipenn.tn.gov.in",
         other_conditions="Studied Classes 6 to 12 in a Tamil Nadu government school"),
    dict(title="Tamil Pudhalvan Scheme", provider="Government of Tamil Nadu",
         scheme_category="Boy student", amount=12000,
         description="Rs 1,000 a month for boys from government and aided schools who go on to college. No income limit." + NOTE,
         genders="Male", courses="Diploma,UG", states="Tamil Nadu",
         required_docs="Aadhaar,Bonafide Certificate,Bank Passbook", official_url="https://dte.tn.gov.in/tamil-pudhalvan",
         other_conditions="Studied in a government school (any medium) or an aided school (Tamil medium)"),
    dict(title="Tamil Nadu First Graduate Scholarship", provider="Government of Tamil Nadu",
         scheme_category="First graduate", amount=0,
         description="The state pays your tuition fee in professional courses if you are the first graduate in your family. "
                     "Hostel, mess and exam fees are not covered." + NOTE,
         courses="UG", states="Tamil Nadu",
         required_docs="First Graduate Certificate,Admission Letter,Parent Declaration", official_url="https://dte.tn.gov.in",
         other_conditions="First graduate in your family (certificate from the Tahsildar); admitted through TNEA single window; not available with PMSS"),
    dict(title="Tamil Nadu BC/MBC/DNC Post-Matric Scholarship", provider="Backward Classes, Most Backward Classes and Minorities Welfare Dept, Tamil Nadu",
         scheme_category="BC/MBC", amount=0,
         description="Fee reimbursement for BC, MBC and DNC students in post-matric courses. Sources disagree on dates and income limits, so check carefully." + NOTE,
         categories="BC,MBC", courses="Diploma,UG,PG,PhD", states="Tamil Nadu",
         required_docs="Community Certificate,Income Certificate,Marksheet,Bank Passbook", official_url="https://umis.tn.gov.in",
         other_conditions="BC students: family income up to Rs 2.5 lakh; MBC and DNC: no limit reported (confirm); apply on UMIS"),
    dict(title="Tamil Nadu Adi Dravidar and Tribal Welfare Post-Matric Scholarship", provider="Adi Dravidar and Tribal Welfare Dept, Tamil Nadu",
         scheme_category="SC/ST", amount=13500,
         description="Fees plus an academic allowance of Rs 2,500 to Rs 13,500 a year by course group and hostel status (amount shown is the highest, for Group I hostellers). "
                     "Apply through your institution." + NOTE,
         max_income=250000, categories="SC,ST", courses="Diploma,UG,PG,PhD", states="Tamil Nadu",
         required_docs="Community Certificate,Income Certificate,Marksheet",
         official_url="https://cms.tn.gov.in/cms_migrated/document/docfiles/adtw_e_cc_2024_25.pdf"),

    # --------------------------------------------------------------- Private
    dict(title="Reliance Foundation Undergraduate Scholarship", provider="Reliance Foundation",
         scheme_category="Private", amount=200000, start_date="2026-08-14", deadline="2026-10-05",
         description="Up to Rs 2 lakh over the whole degree (not per year) for first-year UG students, with a mandatory online aptitude test. "
                     "The 2026-27 window closed on 5 Oct 2026; the next cycle is not announced." + NOTE,
         min_percentage=60, max_income=1500000, courses="UG", eligible_years="1st Year",
         required_docs="Class 12 Marksheet,Income Proof,Aadhaar", official_url="https://scholarships.reliancefoundation.org/UG_Scholarship.aspx",
         other_conditions="60% in Class 12; regular full-time UG course; Indian citizen; online aptitude test"),
    dict(title="HDFC Bank Parivartan ECSS Scholarship", provider="HDFC Bank Parivartan (via Buddy4Study)",
         scheme_category="Private", amount=30000, deadline="2026-10-31",
         description="Rs 15,000 to Rs 75,000 a year depending on level (UG general Rs 30,000, UG professional Rs 50,000, PG professional Rs 75,000). "
                     "The 2026-27 window most likely closed on 31 Oct 2026; sources conflict." + NOTE,
         min_percentage=55, max_income=250000, courses="School,Diploma,UG,PG",
         required_docs="Marksheet,Income Certificate,Admission Proof", official_url="https://www.buddy4study.com/page/parivartans-ecss-programme",
         other_conditions="55% in your last exam; amount depends on your course level"),
]

DEMO_TITLES = (
    "Merit Excellence Scholarship", "Post-Matric Scholarship for SC/ST", "Girl Child Higher Education Grant",
    "Tamil Nadu Merit-cum-Means Scholarship", "Inclusive Education Scholarship", "Rural Talent Scholarship (Closed)",
)


def seed(db, deactivate_demo=False):
    """Insert any missing real schemes. Returns the number inserted."""
    existing = {r[0] for r in db.execute("SELECT title FROM scholarships")}
    added = 0
    for s in REAL:
        if s["title"] in existing:
            continue
        row = {**DEFAULTS, **s}
        cols = ",".join(row)
        marks = ",".join("?" for _ in row)
        db.execute(f"INSERT INTO scholarships ({cols}) VALUES ({marks})", list(row.values()))
        added += 1
    if deactivate_demo:
        db.execute(f"UPDATE scholarships SET is_active=0 WHERE title IN ({','.join('?' for _ in DEMO_TITLES)})",
                   DEMO_TITLES)
    db.commit()
    return added


if __name__ == "__main__":
    import app  # noqa: F401  (creating the app also migrates the database to the newest schema)
    with sqlite3.connect(app.DB_PATH) as conn:
        n = seed(conn, deactivate_demo=True)
        total = conn.execute("SELECT COUNT(*) FROM scholarships WHERE is_active=1").fetchone()[0]
    print(f"Added {n} schemes. Active scholarships now: {total}. Old demo scholarships switched off.")
