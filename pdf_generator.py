import os
import sys
import re
import math
import base64
from datetime import date
import fitz
import arabic_reshaper
from bidi.algorithm import get_display

def resource_path(relative_path):
    """Get absolute path to resource, works for dev and for PyInstaller."""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def sanitize_dossier_name(name: str) -> str:
    """
    Sanitize client names for Windows 11 filesystem compatibility:
    - Strips invalid characters (/ \\ : * ? \" < > | and ASCII control characters)
    - Strips trailing dots and spaces (Windows Explorer restriction)
    - Handles reserved device names (CON, PRN, AUX, NUL, COM1-9, LPT1-9)
    - Clamps to max 100 characters
    - Preserves Arabic Unicode characters
    """
    if not name or not str(name).strip():
        return "Client_Unnamed"
    cleaned = re.sub(r'[\\/*?:"<>|\x00-\x1f]', '_', str(name).strip())
    cleaned = re.sub(r'_+', '_', cleaned).rstrip('. ')
    reserved = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
    if cleaned.upper() in reserved:
        cleaned = f"{cleaned}_client"
    return cleaned[:100] if cleaned else "Client_Unnamed"

def shape_arabic(text: str, base_dir: str = None) -> str:
    """
    Smart shaping and bidirectional reordering helper for Arabic & mixed Arabic/Latin text.
    Uses base_dir='L' for mixed text strings to prevent bracket, punctuation, and colon inversion.
    Includes French accented characters (\u00C0-\u024F) in Latin detection.
    """
    if text is None:
        return ""
    text_str = str(text).strip()
    if not text_str:
        return ""

    has_arabic = any(
        '\u0600' <= ch <= '\u06FF' or 
        '\u0750' <= ch <= '\u077F' or 
        '\u08A0' <= ch <= '\u08FF' or
        '\uFB50' <= ch <= '\uFDFF' or
        '\uFE70' <= ch <= '\uFEFF'
        for ch in text_str
    )
    if not has_arabic:
        return text_str

    try:
        reshaped = arabic_reshaper.reshape(text_str)
        has_latin = any(
            ('A' <= ch <= 'Z' or 'a' <= ch <= 'z' or '\u00C0' <= ch <= '\u024F')
            for ch in text_str
        )
        if base_dir:
            return get_display(reshaped, base_dir=base_dir)
        elif has_latin:
            return get_display(reshaped, base_dir='L')
        return get_display(reshaped)
    except Exception:
        return text_str

def calculate_pv_page_splits(n_cams: int) -> list[int]:
    """
    Computes camera item distribution per page for PV de pose:
    - n_cams <= 25: exactly 1 page (fits table + execution footer block).
    - 26 <= n_cams <= 50: 2 pages with balanced split (no page < 5 cameras).
    - n_cams > 50: multi-page (Page 1 up to 25, continuation pages up to 30, final page >= 5 + footer).
    Guarantees no orphan pages with < 5 items.
    """
    if n_cams <= 25:
        return [n_cams]
    if n_cams <= 50:
        p1 = math.ceil(n_cams / 2)
        return [p1, n_cams - p1]

    pages = []
    p1 = 25
    pages.append(p1)
    rem = n_cams - p1
    while rem > 0:
        if rem <= 28:
            if rem < 5 and len(pages) > 0:
                borrow = 5 - rem
                pages[-1] -= borrow
                rem += borrow
            pages.append(rem)
            break
        else:
            chunk = 30
            if rem - chunk < 5:
                chunk = rem - 5
            pages.append(chunk)
            rem -= chunk
    return pages

ALGERIAN_WILAYAS_LATIN_TO_AR = {
    "adrar": "أدرار", "chlef": "الشلف", "laghouat": "الأغواط", "oum el bouaghi": "أم البواقي",
    "batna": "باتنة", "bejaia": "بجاية", "béjaïa": "بجاية", "biskra": "بسكرة", "bechar": "بشار",
    "béchar": "بشار", "blida": "البليدة", "bouira": "البويرة", "tamanrasset": "تمنراست",
    "tamanghasset": "تمنراست", "tebessa": "تبسة", "tébessa": "تبسة", "tlemcen": "تلمسان",
    "tiaret": "تيارت", "tizi ouzou": "تيزي وزو", "alger": "الجزائر", "algiers": "الجزائر",
    "djelfa": "الجلفة", "jijel": "جيجل", "setif": "سطيف", "sétif": "سطيف", "saida": "سعيدة",
    "saïda": "سعيدة", "skikda": "سكيكدة", "sidi bel abbes": "سيدي بلعباس",
    "sidi bel abbès": "سيدي بلعباس", "annaba": "عنابة", "guelma": "قالمة",
    "constantine": "قسنطينة", "medea": "المدية", "médéa": "المدية", "mostaganem": "مستغانم",
    "msila": "المسيلة", "m'sila": "المسيلة", "mascara": "معسكر", "ouargla": "ورقلة",
    "oran": "وهران", "el bayadh": "البيض", "bayadh": "البيض", "illizi": "إليزي",
    "bordj bou arreridj": "برج بوعريريج", "bba": "برج بوعريريج", "boumerdes": "بومرداس",
    "khemis miliana": "خميس مليانة", "khmis miliana": "خميس مليانة", "ain defla": "عين الدفلى", "aïn defla": "عين الدفلى",
    "boumerdès": "بومرداس", "el tarf": "الطارف", "tarf": "الطارف", "tindouf": "تندوف",
    "tissemsilt": "تيسمسيلت", "el oued": "الوادي", "oued": "الوادي", "khenchela": "خنشلة",
    "souk ahras": "سوق أهراس", "tipaza": "تيبازة", "tipasa": "تيبازة", "mila": "ميلة",
    "ain defla": "عين الدفلى", "aïn defla": "عين الدفلى", "naama": "النعامة",
    "naâma": "النعامة", "ain temouchent": "عين تموشنت", "aïn témouchent": "عين تموشنت",
    "ghardaia": "غرداية", "ghardaïa": "غرداية", "relizane": "غليزان", "timimoun": "تيميمون",
    "bordj badji mokhtar": "برج باجي مختار", "ouled djellal": "أولاد جلال",
    "beni abbes": "بني عباس", "béni abbès": "بني عباس", "in salah": "عين صالح",
    "in guezzam": "عين قزام", "touggourt": "تقرت", "djanet": "جانت",
    "el m'ghair": "المغير", "el meghaier": "المغير", "el meniaa": "المنيعة", "meniaa": "المنيعة"
}

ARABIC_TO_FRENCH_WILAYAS = {
    "أدرار": "Adrar", "الشلف": "Chlef", "الأغواط": "Laghouat", "أم البواقي": "Oum El Bouaghi",
    "باتنة": "Batna", "بجاية": "Béjaïa", "بسكرة": "Biskra", "بشار": "Béchar",
    "البليدة": "Blida", "البويرة": "Bouira", "تمنراست": "Tamanrasset", "تبسة": "Tébessa",
    "تلمسان": "Tlemcen", "تيارت": "Tiaret", "تيزي وزو": "Tizi Ouzou", "الجزائر": "Alger",
    "الجلفة": "Djelfa", "جيجل": "Jijel", "سطيف": "Sétif", "سعيدة": "Saïda",
    "سكيكدة": "Skikda", "سيدي بلعباس": "Sidi Bel Abbès", "عنابة": "Annaba", "قالمة": "Guelma",
    "قسنطينة": "Constantine", "المدية": "Médéa", "مستغانم": "Mostaganem", "المسيلة": "M'Sila",
    "معسكر": "Mascara", "ورقلة": "Ouargla", "وهران": "Oran", "البيض": "El Bayadh",
    "إليزي": "Illizi", "برج بوعريريج": "Bordj Bou Arreridj", "بومرداس": "Boumerdès",
    "الطارف": "El Tarf", "تندوف": "Tindouf", "تيسمسيلت": "Tissemsilt", "الوادي": "El Oued",
    "خنشلة": "Khenchela", "سوق أهراس": "Souk Ahras", "تيبازة": "Tipaza", "ميلة": "Mila",
    "عين الدفلى": "Aïn Defla", "النعامة": "Naâma", "عين تموشنت": "Aïn Témouchent",
    "غرداية": "Ghardaïa", "غليزان": "Relizane", "تيميمون": "Timimoun",
    "برج باجي مختار": "Bordj Badji Mokhtar", "أولاد جلال": "Ouled Djellal",
    "بني عباس": "Béni Abbès", "عين صالح": "In Salah", "عين قزام": "In Guezzam",
    "تقرت": "Touggourt", "جانت": "Djanet", "المغير": "El M'Ghair", "المنيعة": "El Meniaa"
}

def normalize_city(raw_city: str, lang: str = "ar") -> str:
    """Normalize Algerian city/wilaya name to target language ('ar' or 'fr')."""
    if not raw_city or not str(raw_city).strip():
        return "الجزائر" if lang == "ar" else "Alger"
    clean = str(raw_city).strip()
    clean_lower = clean.lower()

    if lang == "ar":
        if any('\u0600' <= ch <= '\u06FF' for ch in clean):
            return clean
        if clean_lower in ALGERIAN_WILAYAS_LATIN_TO_AR:
            return ALGERIAN_WILAYAS_LATIN_TO_AR[clean_lower]
        for lat, ar_w in ALGERIAN_WILAYAS_LATIN_TO_AR.items():
            if lat in clean_lower:
                return ar_w
        return clean
    else:
        if clean in ARABIC_TO_FRENCH_WILAYAS:
            return ARABIC_TO_FRENCH_WILAYAS[clean]
        for ar_w, fr_w in ARABIC_TO_FRENCH_WILAYAS.items():
            if ar_w in clean:
                return fr_w
        if clean_lower in ALGERIAN_WILAYAS_LATIN_TO_AR:
            ar_w = ALGERIAN_WILAYAS_LATIN_TO_AR[clean_lower]
            return ARABIC_TO_FRENCH_WILAYAS.get(ar_w, clean.title())
        return clean.title()

class DossierResult(tuple):
    """
    Hybrid return container for generate_client_dossier:
    Acts as a 3-element tuple (folder, annex1, annex5) for legacy callers,
    while offering complete dictionary / mapping access for modern multi-dossier consumers.
    """
    def __new__(cls, folder, annex1, annex5, pv_reception=None, agreement=None, files=None):
        return super().__new__(cls, (folder, annex1, annex5))

    def __init__(self, folder, annex1, annex5, pv_reception=None, agreement=None, files=None):
        file_list = files or ["annex1.pdf", "annex5.pdf", "agreement.pdf", "pv_reception.pdf"]
        self._dict = {
            "success": True,
            "folder": folder,
            "folder_path": folder,
            "annex1": annex1,
            "annex5": annex5,
            "pv_reception": pv_reception or os.path.join(folder, "pv_reception.pdf"),
            "agreement": agreement or os.path.join(folder, "agreement.pdf"),
            "files": file_list
        }

    def get(self, key, default=None):
        return self._dict.get(key, default)

    def __getitem__(self, key):
        if isinstance(key, str):
            if key in self._dict:
                return self._dict[key]
            raise KeyError(key)
        return super().__getitem__(key)

    def __contains__(self, key):
        if isinstance(key, str):
            return key in self._dict
        return super().__contains__(key)

    def keys(self):
        return self._dict.keys()

    def values(self):
        return self._dict.values()

    def items(self):
        return self._dict.items()

    def to_dict(self):
        return dict(self._dict)

    def __repr__(self):
        return f"<DossierResult {self._dict}>"

class PDFGenerator:
    def __init__(self, templates_dir="templates_pdf"):
        self.templates_dir = resource_path(templates_dir)
        self.annex1_template = os.path.join(self.templates_dir, "annex1_template.pdf")
        self.annex5_template = os.path.join(self.templates_dir, "annex5_template.pdf")
        self.annex3_template = os.path.join(self.templates_dir, "annex3_extended_template.pdf")
        self.annex8_template = os.path.join(self.templates_dir, "annex8_internet_commitment_template.pdf")
        
        # Locate system Arabic TrueType font
        possible_fonts = [
            r"C:\Windows\Fonts\times.ttf",
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\tahoma.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
        ]
        self.font_path = None
        for p in possible_fonts:
            if os.path.exists(p):
                self.font_path = p
                break
        if not self.font_path:
            self.font_path = "helv"
        
        try:
            self.font = fitz.Font(fontfile=self.font_path) if os.path.exists(self.font_path) else None
        except Exception:
            self.font = None

        self.installer_profile = {}

    def set_installer_profile(self, profile: dict):
        """Set installer branding profile and seal/signature images."""
        self.installer_profile = profile or {}

    def _get_signature_city(self, client: dict = None, lang: str = "ar") -> str:
        """
        Return location for signature and stamping based on user/installer configuration or client info.
        Priority:
        1. Configured installer city from Settings (installer_city)
        2. Client city (client.city)
        3. Client address / storage location if containing known wilaya/city
        4. Default to الجزائر (Alger).
        Automatically normalizes to Arabic (e.g., 'البليدة') or French (e.g., 'Blida') according to document language.
        """
        profile = getattr(self, "installer_profile", {}) or {}
        raw_city = (profile.get("city") or "").strip()
        if not raw_city and client:
            raw_city = (client.get("city") or "").strip()
        if not raw_city and client:
            addr = (client.get("address") or client.get("company_hq") or "").strip()
            if addr:
                for k in ALGERIAN_WILAYAS_LATIN_TO_AR:
                    if k in addr.lower():
                        raw_city = k
                        break
                if not raw_city:
                    for ar_w in ARABIC_TO_FRENCH_WILAYAS:
                        if ar_w in addr:
                            raw_city = ar_w
                            break

        if not raw_city:
            raw_city = "الجزائر" if lang == "ar" else "Alger"

        return normalize_city(raw_city, lang=lang)

    def _stamp_installer_seal_and_signature(self, page, seal_rect: fitz.Rect, sig_rect: fitz.Rect = None):
        """Stamp installer company seal and signature onto page if configured and enabled."""
        profile = getattr(self, "installer_profile", {})
        if not profile or not profile.get("enabled"):
            return

        import base64
        seal_b64 = profile.get("seal_image_b64")
        if seal_b64 and seal_rect:
            try:
                s_str = str(seal_b64).strip()
                if ";base64," in s_str:
                    s_str = s_str.split(";base64,", 1)[1]
                seal_bytes = base64.b64decode(s_str)
                if seal_bytes:
                    page.insert_image(seal_rect, stream=seal_bytes, keep_proportion=True)
            except Exception:
                pass

        sig_b64 = profile.get("signature_image_b64")
        target_sig_rect = sig_rect if sig_rect else seal_rect
        if sig_b64 and target_sig_rect:
            try:
                s_str = str(sig_b64).strip()
                if ";base64," in s_str:
                    s_str = s_str.split(";base64,", 1)[1]
                sig_bytes = base64.b64decode(s_str)
                if sig_bytes:
                    page.insert_image(target_sig_rect, stream=sig_bytes, keep_proportion=True)
            except Exception:
                pass

    def shape_arabic(self, text: str, base_dir: str = None) -> str:
        """Instance method shortcut for shape_arabic."""
        return shape_arabic(text, base_dir=base_dir)

    def _stamp_field(self, page, rect, text, fontname="f0", max_size=10.5, min_size=6.0, 
                     align=fitz.TEXT_ALIGN_RIGHT, whiteout=False):
        """Stamps text into exact rectangle with Arabic reshaping and dynamic font auto-scaling."""
        if text is None:
            return
        text_str = str(text).strip()
        if not text_str:
            return

        reshaped = shape_arabic(text_str)

        if whiteout:
            # Mask the preprinted dots cleanly only if explicitly requested
            page.draw_rect(rect, color=(1, 1, 1), fill=(1, 1, 1))

        size = max_size
        if self.font:
            while size >= min_size:
                try:
                    w = self.font.text_length(reshaped, fontsize=size)
                    if w <= rect.width - 2:
                        break
                except Exception:
                    break
                size -= 0.5

        # Vertical centering adjustment
        rc = page.insert_textbox(rect, reshaped, fontname=fontname, fontsize=size, align=align)
        while rc < 0 and size > 4.5:
            size -= 0.5
            rc = page.insert_textbox(rect, reshaped, fontname=fontname, fontsize=size, align=align)

    @staticmethod
    def _insert_box_text(page, rect, text, fontname, max_size=8.5, min_size=5.5, color=(0.10, 0.10, 0.10), align=fitz.TEXT_ALIGN_LEFT):
        """Helper to insert text in PV boxes with auto font downsizing to prevent clipping or dropping."""
        if not text:
            return
        size = max_size
        while size >= min_size:
            rc = page.insert_textbox(rect, text, fontname=fontname, fontsize=size, color=color, align=align)
            if rc >= 0:
                return
            size -= 0.5
        page.insert_textbox(rect, text, fontname=fontname, fontsize=min_size, color=color, align=align)

    def _prepare_client_data(self, client):
        data = dict(client) if client else {}
        display_name = data.get("full_name") or data.get("company_name") or ""
        data["display_name"] = display_name
        return data

    def generate_annex1(self, client_data: dict, purchases: list[dict], output_name="annex1.pdf") -> str | bytes:
        """Stamp client info and aggregated equipment quantities onto Page 18 (Annex 1).
        Automatically paginates across multiple pages when > 3 distinct camera models are declared."""
        if not os.path.exists(self.annex1_template):
            raise FileNotFoundError(f"Template not found: {self.annex1_template}")

        tpl_doc = fitz.open(self.annex1_template)
        doc = fitz.open()

        client = self._prepare_client_data(client_data)
        today = date.today().strftime("%d/%m/%Y")

        dob = client.get("dob", "")
        pob = client.get("pob", "")
        dob_pob = f"{dob} بـ {pob}".strip(" بـ ") if dob or pob else ""
        nat = (client.get("nationality") or "جزائرية").strip()
        if nat.lower() in ("algérienne", "algerienne", "algerian"):
            nat = "جزائرية"

        addr = (client.get("address") or "").strip()
        city = (client.get("city") or "").strip()
        full_addr = addr if (city and city in addr) else (f"{addr}، {city}".strip("، ") if addr or city else "")
        sig_city = self._get_signature_city(client, lang="ar")
        storage = client.get("storage_location") or client.get("company_hq") or full_addr

        # Group Equipment by (designation, nature, model_name, category, sub_category)
        purchases_list = list(purchases) if purchases else []
        grouped = {}
        for c in purchases_list:
            k = (
                c.get("equipment_designation") or "كاميرا مراقبة",
                c.get("equipment_nature") or c.get("model_name") or "",
                c.get("model_name") or "",
                c.get("category") or "",
                c.get("sub_category") or ""
            )
            grouped[k] = grouped.get(k, 0) + 1

        grouped_items = list(grouped.items())
        chunks = [grouped_items[i:i + 3] for i in range(0, len(grouped_items), 3)] or [[]]

        y_start = 441.0
        row_height = 20.0

        for chunk in chunks:
            doc.insert_pdf(tpl_doc, from_page=0, to_page=0)
            page = doc[-1]
            fontname = "helv"
            if self.font_path and os.path.exists(self.font_path):
                try:
                    page.insert_font(fontname="f0", fontfile=self.font_path)
                    fontname = "f0"
                except Exception:
                    fontname = "helv"

            # 1. Identity Fields (floating on top of preprinted points)
            self._stamp_field(page, fitz.Rect(38, 194, 442, 210), client.get("display_name", ""), fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 218, 465, 234), dob_pob, fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 242, 465, 258), nat, fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 266, 465, 282), full_addr, fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 290, 475, 306), client.get("profession", ""), fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 314, 438, 330), client.get("activity_type", ""), fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 338, 440, 354), client.get("accreditation_ref", ""), fontname=fontname)

            # 2. Equipment Table Rows (up to 3 per page)
            for i, (k, qty) in enumerate(chunk):
                y = y_start + (i * row_height)
                desig = k[0]
                nature = f"{k[1]} ({k[2]})" if k[2] and k[2] != k[1] else k[1]
                cat = k[3]
                sub_cat = k[4]

                # Col 1: تعيين التجهيزات (442 - 530)
                self._stamp_field(page, fitz.Rect(442, y, 530, y + row_height - 2), desig, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.0, min_size=6.0)
                # Col 2: طبيعة التجهيزات (312 - 439)
                self._stamp_field(page, fitz.Rect(312, y, 439, y + row_height - 2), nature, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=8.5, min_size=6.0)
                # Col 3: القسم (212 - 309)
                self._stamp_field(page, fitz.Rect(212, y, 309, y + row_height - 2), cat, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.5, min_size=7.0)
                # Col 4: القسم الفرعي (120 - 209)
                self._stamp_field(page, fitz.Rect(120, y, 209, y + row_height - 2), sub_cat, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.5, min_size=7.0)
                # Col 5: الكمية (35 - 117)
                self._stamp_field(page, fitz.Rect(35, y, 117, y + row_height - 2), str(qty), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=8.0)

            # 3. Date & City (City after حرر بـ, Date after في)
            self._stamp_field(page, fitz.Rect(125, 506, 162, 522), sig_city, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=7.0, whiteout=True)
            self._stamp_field(page, fitz.Rect(57, 506, 115, 522), today, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=7.0, whiteout=True)

            # 4. Logistics Lines (floating on top of points)
            self._stamp_field(page, fitz.Rect(38, 557, 430, 573), client.get("origin_country", "الصين"), fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 576, 428, 592), client.get("import_country", "الجزائر"), fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 595, 415, 611), client.get("transport_method", "بري / جوي"), fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 614, 333, 630), storage, fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 633, 375, 649), client.get("security_conditions", "حراسة ونظام إنذار ومراقبة 24/24"), fontname=fontname)

            # 5. Installer Stamp & Signature
            self._stamp_installer_seal_and_signature(page, seal_rect=fitz.Rect(110, 520, 195, 600), sig_rect=fitz.Rect(45, 535, 125, 595))

        tpl_doc.close()

        if output_name is None:
            pdf_bytes = doc.tobytes(deflate=True, garbage=4)
            doc.close()
            return pdf_bytes

        out_path = os.path.abspath(output_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        doc.save(out_path, deflate=True, garbage=4)
        doc.close()
        return out_path

    def generate_annex5(self, client_data: dict, purchases: list[dict] = None, output_name="annex5.pdf") -> str | bytes:
        """Stamp detailed civil and corporate identity onto Page 21 (Annex 5)."""
        if not os.path.exists(self.annex5_template):
            raise FileNotFoundError(f"Template not found: {self.annex5_template}")

        doc = fitz.open(self.annex5_template)
        page = doc[0]
        fontname = "helv"
        if self.font_path and os.path.exists(self.font_path):
            try:
                page.insert_font(fontname="f0", fontfile=self.font_path)
                fontname = "f0"
            except Exception:
                fontname = "helv"

        client = self._prepare_client_data(client_data)
        today = date.today().strftime("%d/%m/%Y")

        # Identity (floating on top of preprinted points)
        self._stamp_field(page, fitz.Rect(38, 252, 430, 268), client.get("display_name", ""), fontname=fontname)
        self._stamp_field(page, fitz.Rect(318, 274, 485, 290), client.get("father_name", ""), fontname=fontname)
        self._stamp_field(page, fitz.Rect(38, 274, 300, 290), client.get("mother_name", ""), fontname=fontname)
        
        dob = client.get("dob", "")
        pob = client.get("pob", "")
        dob_pob = f"{dob} بـ {pob}".strip(" بـ ") if dob or pob else ""
        self._stamp_field(page, fitz.Rect(38, 296, 445, 312), dob_pob, fontname=fontname)

        addr = (client.get("address") or "").strip()
        city = (client.get("city") or "").strip()
        full_addr = addr if (city and city in addr) else (f"{addr}، {city}".strip("، ") if addr or city else "")
        self._stamp_field(page, fitz.Rect(38, 318, 450, 334), full_addr, fontname=fontname)

        # ID Document (exact calibrated dots)
        self._stamp_field(page, fitz.Rect(307, 340, 382, 356), client.get("doc_number", ""), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=8.0, min_size=6.0)
        self._stamp_field(page, fitz.Rect(175, 340, 252, 356), client.get("doc_issuer", ""), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.5, min_size=6.0)
        self._stamp_field(page, fitz.Rect(39, 340, 138, 356), client.get("doc_issue_date", ""), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.5, min_size=6.0)

        # Passport
        self._stamp_field(page, fitz.Rect(308, 362, 443, 378), client.get("passport_number", ""), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=6.0)
        self._stamp_field(page, fitz.Rect(38, 362, 250, 378), client.get("passport_issuer", ""), fontname=fontname, align=fitz.TEXT_ALIGN_RIGHT, max_size=10.0, min_size=6.0)
        self._stamp_field(page, fitz.Rect(310, 384, 445, 400), client.get("passport_issue_date", ""), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=6.0)
        self._stamp_field(page, fitz.Rect(38, 384, 188, 400), client.get("passport_expiry_date", ""), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=6.0)

        # Nationality
        nat = (client.get("nationality") or "جزائرية").strip()
        if nat.lower() in ("algérienne", "algerienne", "algerian"):
            nat = "جزائرية"
        self._stamp_field(page, fitz.Rect(38, 406, 465, 422), nat, fontname=fontname)

        # Corporate
        self._stamp_field(page, fitz.Rect(309, 428, 398, 444), client.get("company_name", ""), fontname=fontname, max_size=10.0, min_size=6.0)
        self._stamp_field(page, fitz.Rect(40, 428, 264, 444), client.get("company_hq", ""), fontname=fontname, max_size=10.0, min_size=6.0)

        # Contact
        self._stamp_field(page, fitz.Rect(341, 450, 467, 466), client.get("phone", ""), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=6.0)
        self._stamp_field(page, fitz.Rect(207, 450, 303, 466), client.get("fax", ""), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=6.0)
        self._stamp_field(page, fitz.Rect(36, 450, 141, 466), client.get("email", ""), fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=8.5, min_size=6.0)

        # Shareholders
        self._stamp_field(page, fitz.Rect(38, 472, 412, 488), client.get("shareholders", ""), fontname=fontname, max_size=10.0, min_size=6.0)

        # Signature city & date (Date after حرر في, City after بـ)
        sig_city = self._get_signature_city(client, lang="ar")
        self._stamp_field(page, fitz.Rect(135, 599, 185, 615), today, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=7.0, whiteout=True)
        self._stamp_field(page, fitz.Rect(55, 599, 133, 615), sig_city, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.0, min_size=7.0, whiteout=True)

        # 5. Installer Stamp & Signature
        self._stamp_installer_seal_and_signature(page, seal_rect=fitz.Rect(110, 620, 195, 700), sig_rect=fitz.Rect(45, 635, 125, 695))

        if output_name is None:
            pdf_bytes = doc.tobytes(deflate=True, garbage=4)
            doc.close()
            return pdf_bytes

        out_path = os.path.abspath(output_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        doc.save(out_path, deflate=True, garbage=4)
        doc.close()
        return out_path

    def generate_annex3(self, client_data: dict, purchases: list[dict] = None, output_name="annex3.pdf") -> str | bytes:
        """
        Stamp client info and individual serialized equipment onto the extended Annex 3 template.
        Paginates automatically across multiple pages (15 camera rows per page) when > 15 cameras.
        """
        if not os.path.exists(self.annex3_template):
            raise FileNotFoundError(f"Template not found: {self.annex3_template}")

        tpl_doc = fitz.open(self.annex3_template)
        doc = fitz.open()

        client = self._prepare_client_data(client_data)
        today = date.today().strftime("%d/%m/%Y")

        addr = (client.get("address") or "").strip()
        city = (client.get("city") or "").strip()
        full_addr = addr if (city and city in addr) else (f"{addr}، {city}".strip("، ") if addr or city else "")
        prof = (client.get("profession") or client.get("activity_type") or "").strip()
        sig_city = self._get_signature_city(client, lang="ar")

        purchases_list = list(purchases) if purchases else []

        # Group cameras by (model_name, equipment_designation, equipment_nature)
        grouped = []
        group_map = {}
        for cam in purchases_list:
            key = (
                (cam.get("model_name") or "").strip(),
                (cam.get("equipment_designation") or "كاميرات مراقبة داخلية").strip(),
                (cam.get("equipment_nature") or "").strip(),
                (cam.get("origin_country") or client.get("origin_country") or "الصين").strip(),
            )
            if key not in group_map:
                entry = {
                    "model_name": key[0],
                    "equipment_designation": key[1],
                    "equipment_nature": key[2],
                    "origin_country": key[3],
                    "serials": [],
                    "count": 0,
                }
                group_map[key] = entry
                grouped.append(entry)
            group_map[key]["count"] += 1
            sn = (cam.get("serial_number") or "").strip()
            if sn:
                group_map[key]["serials"].append(sn)

        y_top = 321.61
        y_bot = 621.61
        table_h = y_bot - y_top  # 300.0 pt
        col_bounds = [29.0, 93.64, 188.60, 247.56, 327.50, 384.47, 472.63, 530.0]

        # Build pages of grouped model rows (splitting a group's serials across pages only if > 42 serials)
        max_lines_per_page = 42
        pages_data = []
        cur_page_groups = []
        cur_lines = 0
        for grp in grouped:
            sns = grp["serials"] or [""]
            grp_total_qty = max(grp.get("count", 0), len(grp["serials"]), 1)
            # Split very large serial lists across pages if needed
            for start in range(0, len(sns), max_lines_per_page):
                slice_sns = sns[start:start + max_lines_per_page]
                needed = max(1, len(slice_sns))
                if cur_page_groups and (cur_lines + needed > max_lines_per_page):
                    pages_data.append(cur_page_groups)
                    cur_page_groups = []
                    cur_lines = 0
                cur_page_groups.append({**grp, "serials": slice_sns, "total_qty": grp_total_qty})
                cur_lines += needed
        if cur_page_groups or not pages_data:
            pages_data.append(cur_page_groups)

        for page_groups in pages_data:
            doc.insert_pdf(tpl_doc, from_page=0, to_page=0)
            page = doc[-1]
            fontname = "helv"
            if self.font_path and os.path.exists(self.font_path):
                try:
                    page.insert_font(fontname="f0", fontfile=self.font_path)
                    fontname = "f0"
                except Exception:
                    fontname = "helv"

            # 1. Identity Fields (floating on top of points)
            self._stamp_field(page, fitz.Rect(38, 154, 405, 170), client.get("display_name", ""), fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 176, 420, 192), full_addr, fontname=fontname)
            self._stamp_field(page, fitz.Rect(38, 198, 365, 214), prof, fontname=fontname)

            # 2. Whiteout preprinted 15-row grid lines inside table body, redraw outer + vertical dividers
            page.draw_rect(fitz.Rect(col_bounds[0] + 0.5, y_top + 0.5, col_bounds[-1] - 0.5, y_bot - 0.5),
                           color=None, fill=(1.0, 1.0, 1.0))
            page.draw_rect(fitz.Rect(col_bounds[0], y_top, col_bounds[-1], y_bot), color=(0.0, 0.0, 0.0), width=0.8)
            for cx in col_bounds[1:-1]:
                page.draw_line(fitz.Point(cx, y_top), fitz.Point(cx, y_bot), color=(0.0, 0.0, 0.0), width=0.8)

            # Distribute vertical height proportionally across model groups (horizontal line ONLY between models)
            total_lines = sum(max(1, len(g["serials"])) for g in page_groups) or 1
            curr_y = y_top
            for g_idx, grp in enumerate(page_groups):
                sns = grp["serials"]
                n_sn = max(1, len(sns))
                # Allocate height proportional to serial count (fills table cleanly)
                if g_idx == len(page_groups) - 1:
                    grp_h = y_bot - curr_y
                else:
                    grp_h = (table_h * n_sn) / total_lines

                # Horizontal divider line ONLY between different models
                if g_idx > 0:
                    page.draw_line(fitz.Point(col_bounds[0], curr_y), fitz.Point(col_bounds[-1], curr_y), color=(0.0, 0.0, 0.0), width=0.8)

                desig = grp["equipment_designation"]
                model_part = grp["model_name"]
                nature_part = grp["equipment_nature"]
                nature = f"{model_part} ({nature_part})".strip(" ()") if nature_part else model_part
                qty = str(grp.get("total_qty") or len(sns) or 1)
                origin = grp["origin_country"]
                purpose = client.get("usage_purpose") or "مهني"
                site_addr = addr or full_addr or "مقر النشاط"

                # Vertical center band for single-value merged cells
                mid_y = curr_y + (grp_h / 2.0)
                band = fitz.Rect(0, max(curr_y + 2, mid_y - 10), 0, min(curr_y + grp_h - 2, mid_y + 10))

                # Col 0 (472.63 - 530.0): تعيين التجهيزات
                self._stamp_field(page, fitz.Rect(473, band.y0, 529, band.y1), desig, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=8.5, min_size=5.5, whiteout=False)
                # Col 1 (384.47 - 472.63): طبيعة التجهيزات
                self._stamp_field(page, fitz.Rect(385, band.y0, 472, band.y1), nature, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=8.5, min_size=5.5, whiteout=False)
                # Col 2 (327.50 - 384.47): كمية التجهيزات
                self._stamp_field(page, fitz.Rect(328, band.y0, 384, band.y1), qty, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=10.5, min_size=7.0, whiteout=False)
                # Col 3 (247.56 - 327.50): الرقم التسلسلي (ALL serials stacked dynamically inside merged cell)
                sn_line_h = min(14.0, (grp_h - 4.0) / n_sn)
                sn_font = round(min(8.5, max(5.2, sn_line_h * 0.78)), 2)
                total_sn_h = n_sn * sn_line_h
                sn_start_y = curr_y + max(2.0, (grp_h - total_sn_h) / 2.0)
                for s_i, sn in enumerate(sns):
                    sy = sn_start_y + (s_i * sn_line_h)
                    self._insert_box_text(
                        page,
                        fitz.Rect(248.5, sy, 326.5, sy + sn_line_h + 1.0),
                        sn,
                        fontname=fontname,
                        max_size=sn_font,
                        min_size=4.8,
                        align=fitz.TEXT_ALIGN_CENTER,
                    )
                # Col 4 (188.60 - 247.56): منشأ التجهيزات
                self._stamp_field(page, fitz.Rect(189, band.y0, 247, band.y1), origin, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.0, min_size=6.0, whiteout=False)
                # Col 5 (93.64 - 188.60): الغرض من استعمال التجهيزات
                self._stamp_field(page, fitz.Rect(94, band.y0, 188, band.y1), purpose, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.0, min_size=6.0, whiteout=False)
                # Col 6 (29.0 - 93.64): مكان الاستعمال
                self._stamp_field(page, fitz.Rect(30, band.y0, 93, band.y1), site_addr, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=8.0, min_size=5.5, whiteout=False)

                curr_y += grp_h

            # 3. Date & City (City after حرر بـ, Date after في)
            self._stamp_field(page, fitz.Rect(155, 638, 192, 654), sig_city, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.5, min_size=6.0, whiteout=True)
            self._stamp_field(page, fitz.Rect(95, 638, 150, 654), today, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.5, min_size=6.0, whiteout=True)

            # 4. Installer Stamp & Signature
            self._stamp_installer_seal_and_signature(page, seal_rect=fitz.Rect(110, 660, 195, 740), sig_rect=fitz.Rect(45, 675, 125, 735))

        tpl_doc.close()

        if output_name is None:
            pdf_bytes = doc.tobytes(deflate=True, garbage=4)
            doc.close()
            return pdf_bytes

        out_path = os.path.abspath(output_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        doc.save(out_path, deflate=True, garbage=4)
        doc.close()
        return out_path

    def generate_annex8(self, client_data: dict, purchases: list[dict] = None, output_name="annex8.pdf") -> str | bytes:
        """
        Stamp client identity and installation site location onto Annex 8:
        Official Internet Non-Connection Commitment Form (Décret exécutif n° 16-61, Page 14).
        """
        if not os.path.exists(self.annex8_template):
            raise FileNotFoundError(f"Template not found: {self.annex8_template}")

        doc = fitz.open(self.annex8_template)
        page = doc[0]
        fontname = "helv"
        if self.font_path and os.path.exists(self.font_path):
            try:
                page.insert_font(fontname="f0", fontfile=self.font_path)
                fontname = "f0"
            except Exception:
                fontname = "helv"

        client = self._prepare_client_data(client_data)
        today = date.today().strftime("%d/%m/%Y")

        # 1. Signatory Name (أنا الممضي أسفله السيد (ة) - floating on top of points)
        c_name = client.get("display_name", "")
        self._stamp_field(page, fitz.Rect(35, 306, 380, 322), c_name, fontname=fontname, align=fitz.TEXT_ALIGN_RIGHT)

        # 2. Installation Location (عنوان مكان استغلال نظام كاميرات المراقبة)
        addr = (client.get("address") or "").strip()
        city = (client.get("city") or "").strip()
        full_addr = addr if (city and city in addr) else (f"{addr}، {city}".strip("، ") if addr or city else "")
        site_loc = client.get("storage_location") or client.get("company_hq") or full_addr
        self._stamp_field(page, fitz.Rect(35, 328, 310, 344), site_loc, fontname=fontname, align=fitz.TEXT_ALIGN_RIGHT)

        # 3. Date & City (City after حرر بـ, Date after في)
        sig_city = self._get_signature_city(client, lang="ar")
        self._stamp_field(page, fitz.Rect(110, 461, 158, 477), sig_city, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.5, min_size=6.0, whiteout=True)
        self._stamp_field(page, fitz.Rect(31, 461, 100, 477), today, fontname=fontname, align=fitz.TEXT_ALIGN_CENTER, max_size=9.5, min_size=6.0, whiteout=True)

        # 4. Installer Stamp & Signature
        self._stamp_installer_seal_and_signature(page, seal_rect=fitz.Rect(100, 480, 180, 560), sig_rect=fitz.Rect(35, 495, 110, 555))

        if output_name is None:
            pdf_bytes = doc.tobytes(deflate=True, garbage=4)
            doc.close()
            return pdf_bytes

        out_path = os.path.abspath(output_name)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        doc.save(out_path, deflate=True, garbage=4)
        doc.close()
        return out_path

    def generate_pv_pose(
        self,
        client: dict,
        cameras: list[dict] = None,
        output_path: str = None,
        output_name: str = None,
        return_bytes: bool = False,
        title_fr: str = "PROCÈS-VERBAL DE RÉCEPTION & DE LIVRAISON",
        title_ar: str = "محضر استلام وتسليم وتثبيت معدات المراقبة بالكاميرات"
    ) -> str | bytes:
        """
        Pure PyMuPDF vector generation of Procès-Verbal de Réception & de Livraison (PV de Pose).
        - Algerian regulatory compliance: Décret exécutif n° 09-410 & Arrêté 23 août 2017 (J.O. n° 54).
        - 2-column Client & Installation Logistics Card.
        - 5-column Itemized Serial Number Table.
        - Deterministic anti-orphan pagination (<= 25 cameras: single-page; 26+ cameras: balanced multi-page).
        - Attestation of technical conformity and bilateral signature/stamp blocks.
        - Compression: deflate=True, garbage=4 (< 850 KB).
        """
        target_path = output_path or output_name
        cameras_list = list(cameras) if cameras else []
        client_data = self._prepare_client_data(client)

        doc = fitz.open()

        page_splits = calculate_pv_page_splits(len(cameras_list))
        total_pages = len(page_splits)

        cid = client_data.get("id") or 1
        try:
            cid_int = int(cid)
        except Exception:
            cid_int = 1
        today_str = date.today().strftime("%d/%m/%Y")
        pv_ref = f"PV-{cid_int:04d}-{date.today().strftime('%Y%m%d')}"
        sig_city_fr = self._get_signature_city(client_data, lang="fr")

        col_x = [35.0, 60.0, 190.0, 310.0, 440.0, 560.0]
        headers = [
            "N°",
            "Désignation (التعيين)",
            "Modèle / Nature (النموذج)",
            "Section (القسم)",
            "N° Série / Barcode (الرقم التسلسلي)"
        ]

        cam_cursor = 0

        for page_idx, count_on_page in enumerate(page_splits):
            p = doc.new_page(width=595.0, height=842.0)
            fname = "helv"
            if self.font_path and os.path.exists(self.font_path):
                try:
                    p.insert_font(fontname="f0", fontfile=self.font_path)
                    fname = "f0"
                except Exception:
                    fname = "helv"

            # 1. Outer Double Border
            p.draw_rect(fitz.Rect(30.0, 30.0, 565.0, 812.0), color=(0.18, 0.28, 0.48), width=1.2)
            p.draw_rect(fitz.Rect(32.0, 32.0, 563.0, 810.0), color=(0.75, 0.80, 0.88), width=0.5)

            if page_idx == 0:
                # Full Primary Header
                p.draw_rect(fitz.Rect(33.0, 33.0, 562.0, 90.0), color=None, fill=(0.94, 0.96, 0.99))
                p.insert_textbox(fitz.Rect(40.0, 38.0, 555.0, 58.0), title_fr,
                                 fontname=fname, fontsize=11.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.12, 0.22, 0.42))
                p.insert_textbox(fitz.Rect(40.0, 56.0, 555.0, 74.0), shape_arabic(title_ar),
                                 fontname=fname, fontsize=11.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.12, 0.22, 0.42))
                p.insert_textbox(fitz.Rect(40.0, 74.0, 555.0, 88.0), f"Réf: {pv_ref}  |  Date: {today_str}",
                                 fontname=fname, fontsize=8.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.35, 0.40, 0.48))

                # Check if Facture mode with installer commercial info
                profile = getattr(self, "installer_profile", {}) or {}
                is_facture = "FACTURE" in (title_fr or "").upper()

                if is_facture and (profile.get("installer_name") or profile.get("company_name")):
                    # 2-Column Commercial Facture Header (y=94..196, exact same bottom as default)
                    y_info = 94.0
                    h_info = 102.0
                    p.draw_rect(fitz.Rect(35.0, y_info, 560.0, y_info + h_info), color=(0.78, 0.82, 0.88), width=0.8, fill=(0.97, 0.98, 1.0))
                    p.draw_line(fitz.Point(320.0, y_info), fitz.Point(320.0, y_info + h_info), color=(0.78, 0.82, 0.88), width=0.8)

                    # Left: Vendor / Commercial Info
                    v_name = profile.get("installer_name") or profile.get("company_name") or ""
                    v_act = profile.get("activity") or "VENTE ET INSTALLATION MATERIEL SENSIBLE"
                    v_addr = profile.get("address") or profile.get("city") or ""
                    v_tel = profile.get("phone") or ""
                    v_rc = profile.get("rc") or ""
                    v_nif = profile.get("nif") or ""
                    v_nis = profile.get("nis") or ""
                    v_ai = profile.get("ai") or ""
                    v_rib = profile.get("rib") or ""

                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 3.0, 315.0, y_info + 16.0), v_name, fname, max_size=9.0, color=(0.12, 0.22, 0.42))
                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 16.0, 315.0, y_info + 28.0), v_act, fname, max_size=6.8, color=(0.25, 0.30, 0.38))
                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 28.0, 315.0, y_info + 40.0), v_addr, fname, max_size=7.0)
                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 40.0, 315.0, y_info + 52.0), f"N° Tél : {v_tel}", fname, max_size=7.0)
                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 52.0, 315.0, y_info + 64.0), f"N° RC : {v_rc}   |   N.A° : {v_ai}", fname, max_size=7.0)
                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 64.0, 315.0, y_info + 76.0), f"NIF : {v_nif}   |   NIS : {v_nis}", fname, max_size=7.0)
                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 76.0, 315.0, y_info + 98.0), f"RIB : {v_rib}", fname, max_size=6.8)

                    # Right: Client Info
                    c_name = client_data.get("company_name") or client_data.get("full_name") or client_data.get("display_name") or "Non spécifié"
                    addr = (client_data.get("address") or "").strip()
                    city = (client_data.get("city") or "").strip()
                    site_addr = f"{addr}، {city}".strip("، ") if addr or city else "Non renseigné"
                    phone = (client_data.get("phone") or "").strip()

                    p.insert_textbox(fitz.Rect(326.0, y_info + 4.0, 555.0, y_info + 18.0),
                                     shape_arabic("A / CLIENT (الزبون):", base_dir='L'),
                                     fontname=fname, fontsize=8.0, color=(0.15, 0.25, 0.45))
                    p.insert_textbox(fitz.Rect(326.0, y_info + 20.0, 555.0, y_info + 54.0),
                                     shape_arabic(c_name, base_dir='L'),
                                     fontname=fname, fontsize=8.5, color=(0.08, 0.12, 0.20))
                    self._insert_box_text(p, fitz.Rect(326.0, y_info + 56.0, 555.0, y_info + 72.0),
                                          shape_arabic(f"Adresse : {site_addr}", base_dir='L'), fname, max_size=7.8)
                    if phone:
                        self._insert_box_text(p, fitz.Rect(326.0, y_info + 74.0, 555.0, y_info + 90.0),
                                              shape_arabic(f"Téléphone : {phone}", base_dir='L'), fname, max_size=7.8)
                else:
                    # Legal Citations Box
                    legal_text = "Établi en application du Décret exécutif n° 09-410 et de l'Arrêté interministériel du 23 août 2017 (J.O. n° 54) régissant les équipements sensibles de vidéosurveillance."
                    p.draw_rect(fitz.Rect(33.0, 94.0, 562.0, 114.0), color=None, fill=(0.98, 0.98, 0.99))
                    p.insert_textbox(fitz.Rect(36.0, 96.0, 559.0, 112.0), legal_text,
                                     fontname=fname, fontsize=7.2, align=fitz.TEXT_ALIGN_CENTER, color=(0.30, 0.35, 0.40))

                    # Client & Site Info Box (2 Columns)
                    y_info = 118.0
                    h_info = 76.0
                    p.draw_rect(fitz.Rect(35.0, y_info, 560.0, y_info + h_info), color=(0.78, 0.82, 0.88), width=0.8, fill=(0.97, 0.98, 1.0))
                    p.draw_line(fitz.Point(297.0, y_info), fitz.Point(297.0, y_info + h_info), color=(0.78, 0.82, 0.88), width=0.8)

                    # Left: Beneficiary / Client
                    c_name = client_data.get("company_name") or client_data.get("full_name") or client_data.get("display_name") or "Non spécifié"
                    doc_num = client_data.get("doc_number", "") or ""
                    doc_iss = client_data.get("doc_issuer", "") or ""
                    doc_id = f"{doc_num} ({doc_iss})".strip(" ()") if doc_num or doc_iss else "Non renseigné"
                    phone = client_data.get("phone", "") or "Non renseigné"

                    p.insert_textbox(fitz.Rect(40.0, y_info + 4.0, 292.0, y_info + 18.0),
                                     shape_arabic("BÉNÉFICIAIRE / CLIENT (الزبون المستفيد):", base_dir='L'),
                                     fontname=fname, fontsize=8.0, color=(0.15, 0.25, 0.45))
                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 20.0, 292.0, y_info + 35.0),
                                          shape_arabic(f"Nom/Entreprise: {c_name}", base_dir='L'), fname, max_size=8.5)
                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 36.0, 292.0, y_info + 51.0),
                                          shape_arabic(f"Pièce ID / RC: {doc_id}", base_dir='L'), fname, max_size=8.0)
                    self._insert_box_text(p, fitz.Rect(40.0, y_info + 52.0, 292.0, y_info + 68.0),
                                          shape_arabic(f"Téléphone / Contact: {phone}", base_dir='L'), fname, max_size=8.0)

                    # Right: Installation Site
                    addr = client_data.get("address", "") or ""
                    city = client_data.get("city", "") or ""
                    site_addr = f"{addr}، {city}".strip("، ") if addr or city else "Non renseigné"
                    storage = client_data.get("storage_location") or client_data.get("company_hq") or site_addr
                    acc_ref = client_data.get("accreditation_ref") or "Non renseigné"

                    p.insert_textbox(fitz.Rect(302.0, y_info + 4.0, 555.0, y_info + 18.0),
                                     shape_arabic("SITE D'INSTALLATION (موقع التثبيت):", base_dir='L'),
                                     fontname=fname, fontsize=8.0, color=(0.15, 0.25, 0.45))
                    self._insert_box_text(p, fitz.Rect(302.0, y_info + 20.0, 555.0, y_info + 35.0),
                                          shape_arabic(f"Adresse Site: {site_addr}", base_dir='L'), fname, max_size=8.5)
                    self._insert_box_text(p, fitz.Rect(302.0, y_info + 36.0, 555.0, y_info + 51.0),
                                          shape_arabic(f"Lieu de Stockage: {storage}", base_dir='L'), fname, max_size=8.0)
                    self._insert_box_text(p, fitz.Rect(302.0, y_info + 52.0, 555.0, y_info + 68.0),
                                          shape_arabic(f"Réf. Autorisation: {acc_ref}", base_dir='L'), fname, max_size=8.0)

                y_tbl_start = 202.0
            else:
                # Compact Continuation Header
                p.draw_rect(fitz.Rect(33.0, 33.0, 562.0, 70.0), color=None, fill=(0.94, 0.96, 0.99))
                p.insert_textbox(fitz.Rect(40.0, 38.0, 555.0, 54.0), f"{title_fr} (SUITE)",
                                 fontname=fname, fontsize=10.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.12, 0.22, 0.42))
                p.insert_textbox(fitz.Rect(40.0, 53.0, 555.0, 67.0), f"Réf: {pv_ref}  |  Page {page_idx + 1} / {total_pages}",
                                 fontname=fname, fontsize=8.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.35, 0.40, 0.48))
                y_tbl_start = 76.0

            # Table Column Headers
            p.draw_rect(fitz.Rect(35.0, y_tbl_start, 560.0, y_tbl_start + 20.0), color=(0.18, 0.28, 0.48), fill=(0.18, 0.28, 0.48))
            for idx_h, h_text in enumerate(headers):
                p.insert_textbox(fitz.Rect(col_x[idx_h], y_tbl_start + 3.0, col_x[idx_h + 1], y_tbl_start + 18.0),
                                 shape_arabic(h_text), fontname=fname, fontsize=7.5,
                                 align=fitz.TEXT_ALIGN_CENTER, color=(1.0, 1.0, 1.0))

            # Table Rows for this page
            curr_y = y_tbl_start + 20.0
            row_h = 17.0

            batch_cams = cameras_list[cam_cursor : cam_cursor + count_on_page]
            for sub_i, cam in enumerate(batch_cams):
                global_idx = cam_cursor + sub_i
                bg = (0.98, 0.98, 0.99) if global_idx % 2 == 0 else (1.0, 1.0, 1.0)
                p.draw_rect(fitz.Rect(35.0, curr_y, 560.0, curr_y + row_h), color=(0.82, 0.85, 0.90), fill=bg, width=0.5)

                c_desig = cam.get("equipment_designation") or "كاميرا مراقبة"
                model_part = cam.get("model_name", "") or ""
                nature_part = cam.get("equipment_nature", "") or ""
                c_mod = f"{model_part} ({nature_part})".strip(" ()") if nature_part else model_part
                c_sec = f"{cam.get('category', '') or ''} / {cam.get('sub_category', '') or ''}".strip(" /")
                c_sn = cam.get("serial_number", "") or ""

                p.insert_textbox(fitz.Rect(col_x[0], curr_y + 2.0, col_x[1], curr_y + row_h),
                                 str(global_idx + 1), fontname=fname, fontsize=8.0, align=fitz.TEXT_ALIGN_CENTER)
                p.insert_textbox(fitz.Rect(col_x[1] + 2.0, curr_y + 2.0, col_x[2] - 2.0, curr_y + row_h),
                                 shape_arabic(c_desig), fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_CENTER)
                p.insert_textbox(fitz.Rect(col_x[2] + 2.0, curr_y + 2.0, col_x[3] - 2.0, curr_y + row_h),
                                 shape_arabic(c_mod, base_dir='L'), fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_CENTER)
                p.insert_textbox(fitz.Rect(col_x[3] + 2.0, curr_y + 2.0, col_x[4] - 2.0, curr_y + row_h),
                                 shape_arabic(c_sec), fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_CENTER)
                p.insert_textbox(fitz.Rect(col_x[4] + 2.0, curr_y + 2.0, col_x[5] - 2.0, curr_y + row_h),
                                 shape_arabic(c_sn), fontname=fname, fontsize=8.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.10, 0.20, 0.50))

                curr_y += row_h

            cam_cursor += count_on_page

            # Execution Block on the Final Page
            if page_idx == total_pages - 1:
                # 1. Total Count Row
                p.draw_rect(fitz.Rect(35.0, curr_y, 560.0, curr_y + 18.0), color=(0.70, 0.75, 0.85), fill=(0.92, 0.94, 0.98), width=0.8)
                p.insert_textbox(fitz.Rect(40.0, curr_y + 2.0, 350.0, curr_y + 16.0),
                                 f"TOTAL ÉQUIPEMENTS INSTALLÉS : {len(cameras_list)} unité(s)",
                                 fontname=fname, fontsize=8.5, color=(0.15, 0.25, 0.45))
                p.insert_textbox(fitz.Rect(360.0, curr_y + 2.0, 555.0, curr_y + 16.0),
                                 shape_arabic(f"المجموع الكلي للمعدات: {len(cameras_list)} كاميرا"),
                                 fontname=fname, fontsize=8.5, align=fitz.TEXT_ALIGN_RIGHT, color=(0.15, 0.25, 0.45))

                # 2. Technical Conformity Attestation
                y_cert = curr_y + 24.0
                p.draw_rect(fitz.Rect(35.0, y_cert, 560.0, y_cert + 46.0), color=(0.80, 0.85, 0.90), fill=(0.97, 0.98, 1.0), width=0.5)
                cert_fr = "Attestation de Conformité : L'installateur certifie la conformité technique de la pose et du fonctionnement des équipements listés ci-dessus. Le client accuse réception des caméras et reconnaît avoir été informé de ses devoirs réglementaires d'exploitation."
                p.insert_textbox(fitz.Rect(40.0, y_cert + 3.0, 555.0, y_cert + 24.0), cert_fr,
                                 fontname=fname, fontsize=7.2, color=(0.25, 0.30, 0.35))
                cert_ar = "يشهد القائم بالتركيب بمطابقة التثبيت والتشغيل التقني للمعدات المذكورة أعلاه طبقاً للمعايير القانونية السارية. ويقر الزبون باستلام الأجهزة بحالة ممتازة."
                p.insert_textbox(fitz.Rect(40.0, y_cert + 25.0, 555.0, y_cert + 42.0), shape_arabic(cert_ar),
                                 fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_RIGHT, color=(0.25, 0.30, 0.35))

                # 3. Dual Signatures & Stamps
                y_sig = y_cert + 52.0
                sig_h = 80.0

                # Left: Installer
                p.draw_rect(fitz.Rect(35.0, y_sig, 290.0, y_sig + sig_h), color=(0.75, 0.80, 0.88), width=0.8)
                p.insert_textbox(fitz.Rect(40.0, y_sig + 4.0, 285.0, y_sig + 18.0), "L'INSTALLATEUR / PRESTATAIRE AGRÉÉ",
                                 fontname=fname, fontsize=8.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.15, 0.25, 0.45))
                p.insert_textbox(fitz.Rect(40.0, y_sig + 19.0, 285.0, y_sig + 32.0), shape_arabic("القائم بالتركيب والاعتماد"),
                                 fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.30, 0.30, 0.30))
                p.insert_textbox(fitz.Rect(40.0, y_sig + 60.0, 285.0, y_sig + 74.0), f"Fait à {sig_city_fr}, le {today_str}",
                                 fontname=fname, fontsize=7.5, color=(0.40, 0.40, 0.40))
                self._stamp_installer_seal_and_signature(p, seal_rect=fitz.Rect(165.0, y_sig + 16.0, 275.0, y_sig + 76.0), sig_rect=fitz.Rect(50.0, y_sig + 25.0, 160.0, y_sig + 65.0))

                # Right: Client
                p.draw_rect(fitz.Rect(305.0, y_sig, 560.0, y_sig + sig_h), color=(0.75, 0.80, 0.88), width=0.8)
                p.insert_textbox(fitz.Rect(310.0, y_sig + 4.0, 555.0, y_sig + 18.0), "LE CLIENT / RÉCEPTIONNAIRE",
                                 fontname=fname, fontsize=8.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.15, 0.25, 0.45))
                p.insert_textbox(fitz.Rect(310.0, y_sig + 19.0, 555.0, y_sig + 32.0), shape_arabic("الزبون المستلم"),
                                 fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.30, 0.30, 0.30))
                p.insert_textbox(fitz.Rect(310.0, y_sig + 33.0, 555.0, y_sig + 46.0), "(Mention \"Bon pour réception et conformité\")",
                                 fontname=fname, fontsize=7.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.40, 0.40, 0.40))
                p.insert_textbox(fitz.Rect(310.0, y_sig + 60.0, 555.0, 74.0 + y_sig), f"Fait le {today_str} | Date et Signature:",
                                 fontname=fname, fontsize=7.2, color=(0.40, 0.40, 0.40))

            # Page Numbering Footer (all pages)
            p.insert_textbox(fitz.Rect(35.0, 814.0, 560.0, 828.0), f"Page {page_idx + 1} / {total_pages}",
                             fontname=fname, fontsize=7.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.45, 0.50, 0.58))

        if target_path:
            out_path = os.path.abspath(target_path)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            doc.save(out_path, deflate=True, garbage=4)
            pdf_bytes = doc.tobytes(deflate=True, garbage=4)
            doc.close()
            if return_bytes:
                return pdf_bytes
            return out_path
        else:
            pdf_bytes = doc.tobytes(deflate=True, garbage=4)
            doc.close()
            return pdf_bytes

    @staticmethod
    def generate_document_preview_pixmaps(doc_bytes, dpi: int = 150) -> list[str]:
        """
        Render document pages to high-resolution PNG pixmaps.
        Accepts PDF bytes, bytearray, file path, or fitz.Document.
        Returns a list of Base64 Data URI strings: ['data:image/png;base64,...'].
        """
        if isinstance(doc_bytes, fitz.Document):
            doc = doc_bytes
            should_close = False
        elif isinstance(doc_bytes, (bytes, bytearray)):
            doc = fitz.open(stream=doc_bytes, filetype="pdf")
            should_close = True
        elif isinstance(doc_bytes, (str, os.PathLike)):
            doc = fitz.open(str(doc_bytes))
            should_close = True
        else:
            raise TypeError(f"Unsupported doc_bytes type: {type(doc_bytes)}")

        pages_b64 = []
        try:
            for page in doc:
                pix = page.get_pixmap(dpi=dpi)
                png_bytes = pix.tobytes("png")
                b64_str = base64.b64encode(png_bytes).decode("ascii")
                pages_b64.append(f"data:image/png;base64,{b64_str}")
        finally:
            if should_close:
                doc.close()

        return pages_b64

    def generate_installer_agreement(
        self,
        client_data: dict,
        purchases: list[dict] = None,
        output_path: str = None
    ) -> bytes:
        """
        Generate official stamped copy of the Installer's Agrément for 1er dossier.
        Endorsed at the bottom of each page (supporting 1, 2, or multi-page documents) with:
        '« تسلم نسخة واحدة إلى السيد : [Client Name] »'
        '« من أجل رخصة اقتناء »'
        accompanied by the installer's stamp, signature, and date.
        
        Strictly conserves ISO A4 dimensions (595 x 842 pt) without print spillover.
        Uses the uploaded agreement document from installer_profile, or templates_pdf/agreement_template.pdf,
        or dynamically synthesizes a vector certificate if no document has been uploaded yet.
        """
        client = self._prepare_client_data(client_data)
        c_full = (client.get("full_name") or "").strip()
        c_comp = (client.get("company_name") or "").strip()
        if c_full and c_comp:
            client_name = f"{c_full} ({c_comp})"
        else:
            client_name = c_full or c_comp or "الزبون"

        today_str = date.today().strftime("%d/%m/%Y")
        inst_city = self._get_signature_city(client, lang="ar")
        inst_city_fr = self._get_signature_city(client, lang="fr")

        profile = getattr(self, "installer_profile", {}) or {}
        doc_b64 = (profile.get("agreement_doc_b64") or "").strip()

        src_doc = None
        if doc_b64:
            try:
                s_clean = doc_b64.split(";base64,", 1)[1] if ";base64," in doc_b64 else doc_b64
                raw_bytes = base64.b64decode(s_clean)
                try:
                    src_doc = fitz.open(stream=raw_bytes, filetype="pdf")
                except Exception:
                    # If image (PNG/JPEG)
                    img_doc = fitz.open(stream=raw_bytes)
                    src_doc = fitz.open()
                    ip = src_doc.new_page(width=595.0, height=842.0)
                    ip.insert_image(ip.rect, stream=raw_bytes, keep_proportion=True)
            except Exception:
                src_doc = None

        out_doc = fitz.open()
        fname = "helv"
        if self.font_path and os.path.exists(self.font_path):
            fname = "f0"

        if src_doc is not None and len(src_doc) > 0:
            # Multi-page stamping conserving strict A4
            for page_idx in range(len(src_doc)):
                p = out_doc.new_page(width=595.0, height=842.0)
                if fname == "f0":
                    try:
                        p.insert_font(fontname="f0", fontfile=self.font_path)
                    except Exception:
                        pass

                # Fit source page into upper 698 pt of A4 (leaving 144 pt at bottom for margins & boxes)
                template_rect = fitz.Rect(15.0, 10.0, 580.0, 698.0)
                p.show_pdf_page(template_rect, src_doc, page_idx)

                # Bottom Area: y = 706 to 822 (20 pt / 7.05 mm safe margin from physical paper bottom)
                # Left: Endorsement box
                box_rect = fitz.Rect(35.0, 706.0, 365.0, 822.0)
                p.draw_rect(box_rect, color=(0.15, 0.25, 0.45), fill=(0.98, 0.99, 1.0), width=1.2)
                p.draw_rect(fitz.Rect(37.0, 708.0, 363.0, 820.0), color=(0.80, 0.85, 0.92), width=0.5)

                p.insert_textbox(fitz.Rect(40.0, 710.0, 360.0, 724.0), shape_arabic("تخصيص رسمي للنسخة - MENTION OBLIGATOIRE"),
                                 fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.20, 0.30, 0.50))
                p.draw_line(fitz.Point(70.0, 726.0), fitz.Point(330.0, 726.0), color=(0.20, 0.30, 0.50), width=0.6)

                t_ar1 = f"« تسلم نسخة واحدة إلى السيد : {client_name} »"
                t_ar2 = "« من أجل رخصة اقتناء »"
                p.insert_textbox(fitz.Rect(40.0, 730.0, 360.0, 754.0), shape_arabic(t_ar1),
                                 fontname=fname, fontsize=10.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.08, 0.15, 0.35))
                p.insert_textbox(fitz.Rect(40.0, 754.0, 360.0, 776.0), shape_arabic(t_ar2),
                                 fontname=fname, fontsize=11.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.70, 0.15, 0.15))

                t_fr = f"Délivré en un seul exemplaire à : {client_name}\naux fins d'obtention de l'autorisation d'acquisition"
                p.insert_textbox(fitz.Rect(40.0, 777.0, 360.0, 804.0), shape_arabic(t_fr, base_dir='L'),
                                 fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.35, 0.40, 0.50))

                p.insert_textbox(fitz.Rect(40.0, 805.0, 360.0, 819.0), shape_arabic(f"حرر بـ: {inst_city} في: {today_str}"),
                                 fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.25, 0.30, 0.40))

                # Right: Installer Stamp & Signature box
                sig_box = fitz.Rect(375.0, 706.0, 560.0, 822.0)
                p.draw_rect(sig_box, color=(0.15, 0.25, 0.45), fill=(0.98, 0.99, 1.0), width=1.0)
                p.draw_rect(fitz.Rect(377.0, 708.0, 558.0, 820.0), color=(0.80, 0.85, 0.92), width=0.5)

                p.insert_textbox(fitz.Rect(380.0, 710.0, 555.0, 724.0), shape_arabic("المتعامل المعتمد"),
                                 fontname=fname, fontsize=9.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.15, 0.20, 0.35))
                p.insert_textbox(fitz.Rect(380.0, 723.0, 555.0, 736.0), "Cachet et Signature de l'Opérateur Agréé",
                                 fontname=fname, fontsize=6.8, align=fitz.TEXT_ALIGN_CENTER, color=(0.35, 0.40, 0.50))
                p.draw_line(fitz.Point(400.0, 738.0), fitz.Point(535.0, 738.0), color=(0.20, 0.30, 0.50), width=0.5)

                # Stamp installer seal and signature if available
                self._stamp_installer_seal_and_signature(p, seal_rect=fitz.Rect(450.0, 742.0, 545.0, 816.0), sig_rect=fitz.Rect(385.0, 749.0, 465.0, 810.0))
        else:
            # Fallback to vector certificate if no document is uploaded or found
            p = out_doc.new_page(width=595.0, height=842.0)
            if fname == "f0":
                try:
                    p.insert_font(fontname="f0", fontfile=self.font_path)
                except Exception:
                    pass

            p.draw_rect(fitz.Rect(30.0, 30.0, 565.0, 812.0), color=(0.18, 0.28, 0.48), width=1.2)
            p.draw_rect(fitz.Rect(32.0, 32.0, 563.0, 810.0), color=(0.75, 0.80, 0.88), width=0.5)

            p.insert_textbox(fitz.Rect(40.0, 38.0, 555.0, 54.0), shape_arabic("الجمهورية الجزائرية الديمقراطية الشعبية"),
                             fontname=fname, fontsize=10.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.15, 0.20, 0.35))
            p.insert_textbox(fitz.Rect(40.0, 52.0, 555.0, 66.0), "RÉPUBLIQUE ALGÉRIENNE DÉMOCRATIQUE ET POPULAIRE",
                             fontname=fname, fontsize=8.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.30, 0.35, 0.45))
            p.insert_textbox(fitz.Rect(40.0, 68.0, 555.0, 82.0), shape_arabic("وزارة الداخلية والجماعات المحلية والتهيئة العمرانية"),
                             fontname=fname, fontsize=9.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.15, 0.20, 0.35))

            p.draw_rect(fitz.Rect(35.0, 95.0, 560.0, 145.0), color=(0.18, 0.28, 0.48), fill=(0.94, 0.96, 0.99), width=1.0)
            p.insert_textbox(fitz.Rect(40.0, 99.0, 555.0, 118.0), shape_arabic("نسخة من رخصة اعتماد القائم بتركيب منظومات المراقبة بالكاميرات"),
                             fontname=fname, fontsize=11.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.10, 0.20, 0.40))
            p.insert_textbox(fitz.Rect(40.0, 118.0, 555.0, 132.0), "COPIE DE L'AGRÉMENT D'INSTALLATEUR DE SYSTÈMES DE VIDÉOSURVEILLANCE",
                             fontname=fname, fontsize=8.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.18, 0.28, 0.48))

            # Installer Info
            inst_comp = profile.get("company_name") or "Entreprise d'Installation Agréée"
            inst_name = profile.get("installer_name") or "Responsable Technique"
            inst_ref = profile.get("accreditation_ref") or "Agrément Ministère de l'Intérieur (En cours)"
            inst_phone = profile.get("phone") or "Non renseigné"

            p.draw_rect(fitz.Rect(35.0, 155.0, 560.0, 245.0), color=(0.78, 0.82, 0.88), fill=(0.97, 0.98, 1.0), width=0.8)
            p.insert_textbox(fitz.Rect(45.0, 160.0, 290.0, 178.0), f"Entreprise: {inst_comp}", fontname=fname, fontsize=8.5)
            p.insert_textbox(fitz.Rect(300.0, 160.0, 550.0, 178.0), shape_arabic(f"المؤسسة / الشركة: {inst_comp}", base_dir='L'), fontname=fname, fontsize=8.5, align=fitz.TEXT_ALIGN_RIGHT)
            p.insert_textbox(fitz.Rect(45.0, 180.0, 290.0, 198.0), f"Responsable: {inst_name}", fontname=fname, fontsize=8.5)
            p.insert_textbox(fitz.Rect(300.0, 180.0, 550.0, 198.0), shape_arabic(f"المسير / المسؤول: {inst_name}", base_dir='L'), fontname=fname, fontsize=8.5, align=fitz.TEXT_ALIGN_RIGHT)
            p.insert_textbox(fitz.Rect(45.0, 200.0, 290.0, 218.0), f"N° d'Agrément: {inst_ref}", fontname=fname, fontsize=8.5)
            p.insert_textbox(fitz.Rect(300.0, 200.0, 550.0, 218.0), shape_arabic(f"رقم الاعتماد: {inst_ref}", base_dir='L'), fontname=fname, fontsize=8.5, align=fitz.TEXT_ALIGN_RIGHT)
            p.insert_textbox(fitz.Rect(45.0, 220.0, 290.0, 238.0), f"Téléphone / Ville: {inst_phone} | {inst_city}", fontname=fname, fontsize=8.5)
            p.insert_textbox(fitz.Rect(300.0, 220.0, 550.0, 238.0), shape_arabic(f"الهاتف والمدينة: {inst_phone} | {inst_city}", base_dir='L'), fontname=fname, fontsize=8.5, align=fitz.TEXT_ALIGN_RIGHT)

            # Prominent Endorsement Box
            box_rect = fitz.Rect(35.0, 260.0, 560.0, 420.0)
            p.draw_rect(box_rect, color=(0.15, 0.25, 0.45), fill=(0.99, 0.99, 1.0), width=1.5)
            p.draw_rect(fitz.Rect(38.0, 263.0, 557.0, 417.0), color=(0.85, 0.88, 0.95), width=0.5)

            p.insert_textbox(fitz.Rect(45.0, 270.0, 550.0, 288.0), shape_arabic("تخصيص رسمي للنسخة - AFFECTATION RÉGLEMENTAIRE DE LA COPIE"),
                             fontname=fname, fontsize=9.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.18, 0.28, 0.48))
            p.draw_line(fitz.Point(100.0, 290.0), fitz.Point(495.0, 290.0), color=(0.18, 0.28, 0.48), width=0.8)

            t_ar = f"« تسلم نسخة واحدة إلى السيد : {client_name} »\n« من أجل رخصة اقتناء »"
            p.insert_textbox(fitz.Rect(45.0, 300.0, 550.0, 355.0), shape_arabic(t_ar),
                             fontname=fname, fontsize=12.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.08, 0.15, 0.35))

            t_fr = f"Délivré en un seul exemplaire à : {client_name}\nAux fins de constitution du dossier de demande d'autorisation d'acquisition (1er Dossier)"
            p.insert_textbox(fitz.Rect(45.0, 360.0, 550.0, 395.0), shape_arabic(t_fr, base_dir='L'),
                             fontname=fname, fontsize=8.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.30, 0.35, 0.45))

            # Bottom Signature & Seal
            y_sig = 440.0
            h_sig = 180.0
            p.draw_rect(fitz.Rect(35.0, y_sig, 560.0, y_sig + h_sig), color=(0.78, 0.82, 0.88), fill=(0.97, 0.98, 1.0), width=0.8)
            p.draw_line(fitz.Point(297.0, y_sig), fitz.Point(297.0, y_sig + h_sig), color=(0.78, 0.82, 0.88), width=0.8)

            p.insert_textbox(fitz.Rect(45.0, y_sig + 15.0, 290.0, y_sig + 32.0), shape_arabic(f"حرر بـ: {inst_city} في: {today_str}"),
                             fontname=fname, fontsize=9.0, color=(0.15, 0.20, 0.35))
            p.insert_textbox(fitz.Rect(45.0, y_sig + 34.0, 290.0, y_sig + 50.0), f"Fait à {inst_city_fr}, le {today_str}",
                             fontname=fname, fontsize=8.5, color=(0.35, 0.40, 0.50))

            p.insert_textbox(fitz.Rect(305.0, y_sig + 15.0, 550.0, y_sig + 32.0), shape_arabic("المتعامل المعتمد"),
                             fontname=fname, fontsize=10.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.15, 0.20, 0.35))
            p.insert_textbox(fitz.Rect(305.0, y_sig + 32.0, 550.0, y_sig + 46.0), "Cachet et Signature de l'Opérateur Agréé",
                             fontname=fname, fontsize=7.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.35, 0.40, 0.50))

            self._stamp_installer_seal_and_signature(p, seal_rect=fitz.Rect(430.0, y_sig + 55.0, 530.0, y_sig + 145.0), sig_rect=fitz.Rect(340.0, y_sig + 65.0, 430.0, y_sig + 135.0))

        doc_bytes = out_doc.tobytes()
        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(doc_bytes)

        return doc_bytes

    def get_document_preview(self, client_data: dict, cameras: list[dict] = None, doc_type: str = "annex1") -> dict:
        """
        Generate in-memory document, render Pixmap PNGs, and return preview payload.
        doc_type: 'annex1', 'annex5', or 'pv_pose' / 'pv_reception'.
        Returns: { 'success': True, 'doc_type': ..., 'title': ..., 'client_name': ..., 'pages': [...], 'pdf_base64': ..., 'page_count': int, 'error': None }
        """
        try:
            cameras_list = list(cameras) if cameras else []
            dtype = str(doc_type).lower().strip()
            
            if "1" in dtype or "annex1" in dtype or "annexe1" in dtype:
                title = "Annexe 1 - Déclaration d'Équipements"
                doc_bytes = self.generate_annex1(client_data, cameras_list, output_name=None)
            elif "3" in dtype or "annex3" in dtype or "annexe3" in dtype:
                title = "Annexe 3 - Demande d'Autorisation d'Exploitation (Tableau Étendu)"
                doc_bytes = self.generate_annex3(client_data, cameras_list, output_name=None)
            elif "5" in dtype or "annex5" in dtype or "annexe5" in dtype:
                title = "Annexe 5 - Fiche de Renseignements"
                doc_bytes = self.generate_annex5(client_data, cameras_list, output_name=None)
            elif "8" in dtype or "annex8" in dtype or "annexe8" in dtype:
                title = "Annexe 8 - Engagement de Non-Connexion à Internet"
                doc_bytes = self.generate_annex8(client_data, cameras_list, output_name=None)
            elif "facture" in dtype or "serie" in dtype:
                title = "Facture Numéro de Série"
                doc_bytes = self.generate_facture_serials(client_data, cameras_list, output_path=None, return_bytes=True)
            elif "pv" in dtype or "pose" in dtype or "reception" in dtype:
                title = "Procès-Verbal de Réception / Bordereau de Livraison"
                doc_bytes = self.generate_pv_pose(client_data, cameras_list, output_path=None)
            elif "agree" in dtype or "agrement" in dtype or "agrément" in dtype or "اعتماد" in dtype:
                title = "Agrément de l'Installateur (Copie)"
                doc_bytes = self.generate_installer_agreement(client_data, cameras_list, output_path=None)
            else:
                return {
                    "success": False,
                    "doc_type": doc_type,
                    "title": "",
                    "client_name": "",
                    "page_count": 0,
                    "pages": [],
                    "pdf_base64": "",
                    "error": f"Unknown document type: '{doc_type}'. Expected 'annex1', 'annex3', 'annex5', 'annex8', 'pv_pose', or 'agreement'."
                }

            pages = self.generate_document_preview_pixmaps(doc_bytes, dpi=150)
            pdf_b64 = base64.b64encode(doc_bytes).decode("ascii")
            
            client = self._prepare_client_data(client_data)
            display_name = client.get("display_name", "")

            return {
                "success": True,
                "doc_type": doc_type,
                "title": title,
                "client_name": display_name,
                "page_count": len(pages),
                "pages": pages,
                "pdf_base64": pdf_b64,
                "error": None
            }
        except Exception as e:
            return {
                "success": False,
                "doc_type": doc_type,
                "title": "",
                "client_name": "",
                "page_count": 0,
                "pages": [],
                "pdf_base64": "",
                "error": str(e)
            }

    # Contract alias for test suite compatibility
    get_document_preview_data = get_document_preview

    @staticmethod
    def _merge_pdf_files(pdf_paths: list[str], output_path: str) -> str:
        """Merge a list of PDF file paths into a single print-ready PDF."""
        merged = fitz.open()
        try:
            for p in pdf_paths:
                if p and os.path.exists(p):
                    src = fitz.open(p)
                    try:
                        merged.insert_pdf(src)
                    finally:
                        src.close()
            out_abs = os.path.abspath(output_path)
            os.makedirs(os.path.dirname(out_abs), exist_ok=True)
            merged.save(out_abs, deflate=True, garbage=4)
            return out_abs
        finally:
            merged.close()

    def generate_client_dossier(
        self,
        client_data: dict,
        purchases: list[dict] = None,
        base_dir: str = "dossiers",
        parent_folder: str = None,
        dossier_type: str = "1er dossier",
        **kwargs
    ) -> DossierResult:
        """
        Generate all 1er dossier regulatory documents + merged print-ready PDF into:
        <selected_root>/<Client_Name>/1er dossier/
        """
        purchases_list = list(purchases) if purchases else []
        client = self._prepare_client_data(client_data)
        client_name = client.get("full_name") or client.get("company_name") or f"Client_{client.get('id', 'new')}"
        sanitized_name = sanitize_dossier_name(client_name)

        # Support both base_dir and parent_folder
        root_dir = parent_folder if parent_folder is not None else base_dir
        client_dir = os.path.join(root_dir, sanitized_name, dossier_type)
        os.makedirs(client_dir, exist_ok=True)

        # Initialize extensible slot 2eme dossier
        slot_2eme = os.path.join(root_dir, sanitized_name, "2eme dossier")
        os.makedirs(slot_2eme, exist_ok=True)

        p1 = os.path.join(client_dir, "annex1.pdf")
        p5 = os.path.join(client_dir, "annex5.pdf")
        p_agree = os.path.join(client_dir, "agreement.pdf")
        p_pv = os.path.join(client_dir, "pv_reception.pdf")
        p_merged = os.path.join(client_dir, "dossier_complet_1er.pdf")

        self.generate_annex1(client, purchases_list, output_name=p1)
        self.generate_annex5(client, purchases_list, output_name=p5)
        self.generate_installer_agreement(client, purchases_list, output_path=p_agree)
        self.generate_pv_pose(client, purchases_list, output_path=p_pv)
        self._merge_pdf_files([p1, p5, p_agree, p_pv], p_merged)

        res = DossierResult(client_dir, p1, p5, pv_reception=p_pv, agreement=p_agree)
        res._dict["merged_pdf"] = p_merged
        return res

    def generate_facture_serials(
        self,
        client: dict,
        cameras: list[dict] = None,
        output_path: str = None,
        return_bytes: bool = False
    ) -> str | bytes:
        """
        Generate 'Facture Numéro de Série' matching the clean commercial invoice template:
        - Crisp outer frame, bold title, right-aligned date.
        - 2-column Vendor (commercial info) & Client box.
        - Compact gray-header serial table that fills each page cleanly (no wasted empty space).
        - Total row + CACHET & SIGNATURE on the left only (no client signature box).
        """
        cameras_list = list(cameras) if cameras else []
        client_data = self._prepare_client_data(client)
        profile = getattr(self, "installer_profile", {}) or {}
        today_str = date.today().strftime("%d/%m/%Y")

        doc = fitz.open()

        # Group cameras by (model_name, equipment_designation) -> 1 merged row per distinct model
        grouped = []
        group_map = {}
        for cam in cameras_list:
            key = (
                (cam.get("model_name") or "").strip(),
                (cam.get("equipment_designation") or "كاميرات مراقبة داخلية").strip(),
            )
            if key not in group_map:
                entry = {"model_name": key[0], "equipment_designation": key[1], "serials": [], "count": 0}
                group_map[key] = entry
                grouped.append(entry)
            group_map[key]["count"] += 1
            sn = (cam.get("serial_number") or "").strip()
            if sn:
                group_map[key]["serials"].append(sn)

        for grp in grouped:
            grp["total_qty"] = max(grp.get("count", 0), len(grp["serials"]), 1)

        col_x = [38.0, 68.0, 215.0, 365.0, 505.0, 557.0]
        headers = ["N°", "Désignation", "Modèle", "N° Série", "Qté"]

        # Dynamic line height for serials inside merged cells
        total_serials = sum(max(1, len(g["serials"])) for g in grouped) or 1
        single_page_avail = 686.0 - 214.0  # 472.0 pt
        min_line_h = 11.5
        max_line_h = 20.0

        if total_serials * min_line_h <= single_page_avail:
            sn_line_h = min(max_line_h, max(min_line_h, (single_page_avail - 8.0 * len(grouped)) / total_serials))
            pages_groups = [grouped]
        else:
            sn_line_h = 13.5
            max_sn_p1 = int((796.0 - 214.0) // sn_line_h)
            max_sn_cont = int((796.0 - 76.0) // sn_line_h)
            pages_groups = []
            cur_pg = []
            cur_cnt = 0
            cap = max_sn_p1
            for grp in grouped:
                sns = grp["serials"] or [""]
                grp_total_qty = grp["total_qty"]
                for start in range(0, len(sns), cap):
                    sl = sns[start:start + cap]
                    if cur_pg and cur_cnt + len(sl) > cap:
                        pages_groups.append(cur_pg)
                        cur_pg = []
                        cur_cnt = 0
                        cap = max_sn_cont
                    cur_pg.append({**grp, "serials": sl, "total_qty": grp_total_qty})
                    cur_cnt += len(sl)
            if cur_pg or not pages_groups:
                pages_groups.append(cur_pg)

        sn_font = round(min(9.2, max(6.5, sn_line_h * 0.62)), 2)
        cell_font = round(min(9.5, max(7.5, sn_font + 0.8)), 2)
        total_pages = len(pages_groups)

        grp_counter = 0
        for page_idx, page_groups in enumerate(pages_groups):
            p = doc.new_page(width=595.0, height=842.0)
            fname = "helv"
            if self.font_path and os.path.exists(self.font_path):
                try:
                    p.insert_font(fontname="f0", fontfile=self.font_path)
                    fname = "f0"
                except Exception:
                    fname = "helv"

            # Outer invoice frame (matching uploaded template)
            p.draw_rect(fitz.Rect(28.0, 28.0, 567.0, 814.0), color=(0.15, 0.15, 0.15), width=1.0)

            if page_idx == 0:
                # Title & Date
                p.insert_textbox(fitz.Rect(38.0, 36.0, 557.0, 60.0), "Facture Numéro de Série",
                                 fontname=fname, fontsize=15.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.05, 0.05, 0.05))
                p.insert_textbox(fitz.Rect(380.0, 62.0, 555.0, 76.0), f"Date : {today_str}",
                                 fontname=fname, fontsize=8.5, align=fitz.TEXT_ALIGN_RIGHT, color=(0.1, 0.1, 0.1))

                # 2-Column Vendor & Client Box
                y_box = 78.0
                h_box = 108.0
                p.draw_rect(fitz.Rect(38.0, y_box, 557.0, y_box + h_box), color=(0.15, 0.15, 0.15), width=0.8)
                p.draw_line(fitz.Point(318.0, y_box), fitz.Point(318.0, y_box + h_box), color=(0.15, 0.15, 0.15), width=0.8)

                v_name = profile.get("installer_name") or profile.get("company_name") or "BENREKIA MISSOUM"
                v_addr = profile.get("address") or "Rue Ghaida Benyoucef Khemis Miliana"
                v_tel = profile.get("phone") or "0781044943 / 0663537681"
                v_rc = profile.get("rc") or "44/00-3872005A24"
                v_nif = profile.get("nif") or "199309010172334"
                v_nis = profile.get("nis") or "19309010172317604400"
                v_ai = profile.get("ai") or "44 040 003 665"
                v_rib = profile.get("rib") or "01100511700177518753 CNEP BANQUE KHEMIS MILIANA 511"

                lines_left = [
                    (v_name, 8.8),
                    ("VENTE DE MATERIEL INFORMATIQUE", 7.0),
                    ("VENTE ET INSTALLATION MATERIEL SENSIBLE", 7.0),
                    (v_addr, 7.0),
                    (f"N° TELEPHONE : {v_tel}", 7.0),
                    (f"N° RC : {v_rc}", 7.0),
                    (f"NIF : {v_nif}   |   NIS : {v_nis}", 6.8),
                    (f"N.A° : {v_ai}", 7.0),
                    (f"RIB : {v_rib}", 6.6),
                ]
                ly = y_box + 3.0
                for txt, fsz in lines_left:
                    self._insert_box_text(p, fitz.Rect(42.0, ly, 314.0, ly + 11.5), txt, fname, max_size=fsz, color=(0.05, 0.05, 0.05))
                    ly += 11.2

                # Right: Client Box
                c_name = client_data.get("company_name") or client_data.get("full_name") or client_data.get("display_name") or ""
                addr = (client_data.get("address") or "").strip()
                city = (client_data.get("city") or "").strip()
                site_addr = addr if (city and city in addr) else (f"{addr}، {city}".strip("، ") if addr or city else "")
                phone = (client_data.get("phone") or "").strip()

                p.insert_textbox(fitz.Rect(324.0, y_box + 6.0, 553.0, y_box + 48.0),
                                 shape_arabic(f"A : {c_name}", base_dir='L'),
                                 fontname=fname, fontsize=8.5, color=(0.05, 0.05, 0.05))
                p.insert_textbox(fitz.Rect(324.0, y_box + 52.0, 553.0, y_box + 74.0),
                                 shape_arabic(f"Adresse : {site_addr}", base_dir='L'),
                                 fontname=fname, fontsize=8.0, color=(0.05, 0.05, 0.05))
                p.insert_textbox(fitz.Rect(324.0, y_box + 76.0, 553.0, y_box + 94.0),
                                 f"Téléphone : {phone}",
                                 fontname=fname, fontsize=8.0, color=(0.05, 0.05, 0.05))

                y_tbl = y_box + h_box + 10.0
            else:
                p.insert_textbox(fitz.Rect(38.0, 36.0, 557.0, 54.0), f"Facture Numéro de Série (Suite) - Page {page_idx + 1}/{total_pages}",
                                 fontname=fname, fontsize=10.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.05, 0.05, 0.05))
                y_tbl = 58.0

            # Gray Table Header (5-column structure kept intact)
            p.draw_rect(fitz.Rect(col_x[0], y_tbl, col_x[-1], y_tbl + 18.0), color=(0.15, 0.15, 0.15), fill=(0.82, 0.82, 0.82), width=0.8)
            for idx_h, h_text in enumerate(headers):
                if idx_h > 0:
                    p.draw_line(fitz.Point(col_x[idx_h], y_tbl), fitz.Point(col_x[idx_h], y_tbl + 18.0), color=(0.15, 0.15, 0.15), width=0.6)
                p.insert_textbox(fitz.Rect(col_x[idx_h] + 2.0, y_tbl + 3.0, col_x[idx_h + 1] - 2.0, y_tbl + 16.0),
                                 h_text, fontname=fname, fontsize=8.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.05, 0.05, 0.05))

            # Merged Rows: 1 row per distinct camera model (horizontal line ONLY between models)
            curr_y = y_tbl + 18.0
            for grp in page_groups:
                grp_counter += 1
                sns = grp["serials"]
                n_sn = max(1, len(sns))
                grp_h = max(24.0, (n_sn * sn_line_h) + 8.0)

                p.draw_rect(fitz.Rect(col_x[0], curr_y, col_x[-1], curr_y + grp_h), color=(0.25, 0.25, 0.25), width=0.7)
                for cx in col_x[1:-1]:
                    p.draw_line(fitz.Point(cx, curr_y), fitz.Point(cx, curr_y + grp_h), color=(0.25, 0.25, 0.25), width=0.7)

                mid_y = curr_y + (grp_h / 2.0)
                band_y0 = max(curr_y + 2.0, mid_y - 8.0)
                band_y1 = min(curr_y + grp_h - 2.0, mid_y + 8.0)

                c_desig = grp["equipment_designation"]
                c_mod = grp["model_name"]
                c_qty = str(grp.get("total_qty") or len(sns) or 1)

                self._insert_box_text(p, fitz.Rect(col_x[0] + 1.0, band_y0, col_x[1] - 1.0, band_y1),
                                      f"{grp_counter:03d}", fname, max_size=cell_font, min_size=6.5, align=fitz.TEXT_ALIGN_CENTER)
                self._insert_box_text(p, fitz.Rect(col_x[1] + 2.0, band_y0, col_x[2] - 2.0, band_y1),
                                      shape_arabic(c_desig), fname, max_size=cell_font, min_size=6.5, align=fitz.TEXT_ALIGN_CENTER)
                self._insert_box_text(p, fitz.Rect(col_x[2] + 2.0, band_y0, col_x[3] - 2.0, band_y1),
                                      shape_arabic(c_mod, base_dir='L'), fname, max_size=cell_font, min_size=6.5, align=fitz.TEXT_ALIGN_CENTER)

                # Merged N° Série cell: stack all serial numbers cleanly inside
                sn_start_y = curr_y + max(4.0, (grp_h - (n_sn * sn_line_h)) / 2.0)
                for s_i, sn in enumerate(sns):
                    sy = sn_start_y + (s_i * sn_line_h)
                    self._insert_box_text(p, fitz.Rect(col_x[3] + 2.0, sy, col_x[4] - 2.0, sy + sn_line_h + 1.0),
                                          sn, fname, max_size=sn_font, min_size=5.2, align=fitz.TEXT_ALIGN_CENTER, color=(0.05, 0.05, 0.05))

                self._insert_box_text(p, fitz.Rect(col_x[4] + 1.0, band_y0, col_x[5] - 1.0, band_y1),
                                      c_qty, fname, max_size=cell_font + 0.5, min_size=7.0, align=fitz.TEXT_ALIGN_CENTER)
                curr_y += grp_h

            # Final Page: Total Row + Cachet & Signature ONLY (no client signature)
            if page_idx == total_pages - 1:
                p.draw_rect(fitz.Rect(col_x[0], curr_y, col_x[-1], curr_y + 18.0), color=(0.15, 0.15, 0.15), fill=(0.93, 0.93, 0.93), width=0.8)
                p.insert_textbox(fitz.Rect(col_x[0] + 6.0, curr_y + 3.0, col_x[4] - 6.0, curr_y + 16.0),
                                 "TOTAL ÉQUIPEMENTS", fontname=fname, fontsize=8.0, align=fitz.TEXT_ALIGN_RIGHT, color=(0.05, 0.05, 0.05))
                p.insert_textbox(fitz.Rect(col_x[4], curr_y + 3.0, col_x[5], curr_y + 16.0),
                                 str(len(cameras_list)), fontname=fname, fontsize=8.5, align=fitz.TEXT_ALIGN_CENTER, color=(0.05, 0.05, 0.05))

                y_sig = curr_y + 26.0
                p.insert_textbox(fitz.Rect(42.0, y_sig, 220.0, y_sig + 14.0), "CACHET & SIGNATURE",
                                 fontname=fname, fontsize=8.5, color=(0.05, 0.05, 0.05))
                p.draw_line(fitz.Point(42.0, y_sig + 13.0), fitz.Point(145.0, y_sig + 13.0), color=(0.05, 0.05, 0.05), width=0.6)
                self._stamp_installer_seal_and_signature(
                    p,
                    seal_rect=fitz.Rect(45.0, y_sig + 16.0, 145.0, y_sig + 86.0),
                    sig_rect=fitz.Rect(145.0, y_sig + 22.0, 235.0, y_sig + 80.0)
                )

            if total_pages > 1:
                p.insert_textbox(fitz.Rect(38.0, 800.0, 557.0, 812.0), f"Page {page_idx + 1} / {total_pages}",
                                 fontname=fname, fontsize=7.0, align=fitz.TEXT_ALIGN_CENTER, color=(0.35, 0.35, 0.35))

        if output_path:
            out_path = os.path.abspath(output_path)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            doc.save(out_path, deflate=True, garbage=4)
            pdf_bytes = doc.tobytes(deflate=True, garbage=4)
            doc.close()
            return pdf_bytes if return_bytes else out_path
        pdf_bytes = doc.tobytes(deflate=True, garbage=4)
        doc.close()
        return pdf_bytes

    def generate_second_dossier(
        self,
        client_data: dict,
        purchases: list[dict] = None,
        base_dir: str = "dossiers",
        parent_folder: str = None,
        **kwargs
    ) -> dict:
        """
        Generate 2ème Dossier (Exploitation phase) documents into <root>/<Client_Name>/2eme dossier/:
        - annex3.pdf: Extended Table sensitive equipment exploitation license request (Official Gazette #63)
        - annex8.pdf: Official internet non-connection commitment (Décret exécutif n° 16-61)
        - pv_reception.pdf: Technical delivery and installation receipt (PV de pose)
        """
        purchases_list = list(purchases) if purchases else []
        client = self._prepare_client_data(client_data)
        client_name = client.get("full_name") or client.get("company_name") or f"Client_{client.get('id', 'new')}"
        sanitized_name = sanitize_dossier_name(client_name)

        root_dir = parent_folder if parent_folder is not None else base_dir
        client_dir = os.path.join(root_dir, sanitized_name, "2eme dossier")
        os.makedirs(client_dir, exist_ok=True)

        p3 = os.path.join(client_dir, "annex3.pdf")
        p8 = os.path.join(client_dir, "annex8.pdf")
        p_pv = os.path.join(client_dir, "facture numero de serie.pdf")
        p_merged = os.path.join(client_dir, "dossier_complet_2eme.pdf")

        self.generate_annex3(client, purchases_list, output_name=p3)
        self.generate_annex8(client, purchases_list, output_name=p8)
        self.generate_facture_serials(client, purchases_list, output_path=p_pv)
        self._merge_pdf_files([p3, p8, p_pv], p_merged)

        return {
            "success": True,
            "dossier_type": "2eme_dossier",
            "folder": client_dir,
            "folder_path": client_dir,
            "annex3": p3,
            "annex8": p8,
            "pv_reception": p_pv,
            "merged_pdf": p_merged,
            "files": ["annex3.pdf", "annex8.pdf", "facture numero de serie.pdf", "dossier_complet_2eme.pdf"],
            "client_name": client.get("full_name") or client.get("company_name")
        }

# Module-level convenience functions
generate_document_preview_pixmaps = PDFGenerator.generate_document_preview_pixmaps

def generate_pv_pose(client: dict, cameras: list[dict] = None, output_path: str = None, **kwargs):
    """Module-level generator for PV de pose."""
    gen = PDFGenerator()
    return gen.generate_pv_pose(client, cameras, output_path=output_path, **kwargs)
